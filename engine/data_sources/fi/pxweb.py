"""Generic PxWeb v1 client, shared by Luke (statdb.luke.fi) and Statistics Finland (pxdata.stat.fi).

Analogy: a PxWeb table is a Rubik's cube of numbers. Each face is a variable (year, region, crop, measure).
A query picks a slice of each face, and the answer is every cell where the slices meet. ``GET`` on a table
returns the faces (metadata); ``POST`` with a selection returns the cells.

We ask for ``"format": "json"`` because both services return the same simple shape for it:
``{"columns": [{code, text, type}], "data": [{"key": [...], "values": [...]}]}``.

Limits (Statistics Finland, checked 2026-12-17): 30 queries per 10 s and about 100,000 cells per query.
Luke publishes no limit; we treat it the same.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Optional

from ._shared import ConnectorError, Transport, debug

MAX_CELLS = 100_000


@dataclass(frozen=True)
class PxVariable:
    code: str
    text: str
    values: list[str]
    valueTexts: list[str]
    time: bool = False
    elimination: bool = False

    def label(self, value: str) -> str:
        try:
            return self.valueTexts[self.values.index(value)]
        except ValueError:
            return value


@dataclass(frozen=True)
class PxTable:
    url: str
    title: str
    variables: list[PxVariable]

    def variable(self, code: str) -> PxVariable:
        for v in self.variables:
            if v.code == code:
                return v
        raise KeyError(f"{code} not in table {self.url}; have {[v.code for v in self.variables]}")


@dataclass
class PxRow:
    """One cell with its coordinates. ``key`` maps variable code -> value code; ``labels`` -> readable text."""
    key: dict[str, str]
    labels: dict[str, str]
    values: dict[str, Optional[float]] = field(default_factory=dict)


def parse_metadata(url: str, meta: Any) -> PxTable:
    if not isinstance(meta, dict) or "variables" not in meta:
        raise ConnectorError("pxweb", "metadata has no 'variables'; is the table path right?", url=url,
                             hint="Open the base URL in a browser and browse to the .px table.")
    variables = [PxVariable(code=v["code"], text=v.get("text", v["code"]), values=list(v.get("values", [])),
                            valueTexts=list(v.get("valueTexts", v.get("values", []))), time=bool(v.get("time")),
                            elimination=bool(v.get("elimination"))) for v in meta["variables"]]
    return PxTable(url=url, title=meta.get("title", ""), variables=variables)


def build_query(selection: dict[str, Iterable[str] | str]) -> dict:
    """``{"A": ["2025"], "MK": "SSS"}`` -> PxWeb query body. ``"*"`` in a value list means all values."""
    query = []
    for code, values in selection.items():
        vals = [values] if isinstance(values, str) else list(values)
        if vals == ["*"]:
            query.append({"code": code, "selection": {"filter": "all", "values": ["*"]}})
        else:
            query.append({"code": code, "selection": {"filter": "item", "values": vals}})
    return {"query": query, "response": {"format": "json"}}


def estimate_cells(table: PxTable, selection: dict[str, Iterable[str] | str]) -> int:
    total = 1
    for v in table.variables:
        sel = selection.get(v.code)
        if sel is None:
            total *= 1 if v.elimination else len(v.values)
        else:
            vals = [sel] if isinstance(sel, str) else list(sel)
            total *= len(v.values) if vals == ["*"] else len(vals)
    return total


def _num(x: Any) -> Optional[float]:
    """PxWeb uses '.', '..', '...', '-' and '' for missing or confidential cells. Keep them as None."""
    if x is None:
        return None
    s = str(x).strip().replace(",", ".")
    if s in {"", ".", "..", "...", "-", "--"}:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def parse_rows(table: PxTable, payload: Any, url: str) -> list[PxRow]:
    if not isinstance(payload, dict) or "columns" not in payload or "data" not in payload:
        raise ConnectorError("pxweb", "response is not PxWeb 'json' format", url=url)
    cols = payload["columns"]
    dims = [c for c in cols if c.get("type") in ("d", "t")]
    measures = [c for c in cols if c.get("type") == "c"]
    rows: list[PxRow] = []
    for item in payload["data"]:
        key = dict(zip((d["code"] for d in dims), item["key"]))
        labels = {}
        for code, value in key.items():
            try:
                labels[code] = table.variable(code).label(value)
            except KeyError:
                labels[code] = value
        values = {m["code"]: _num(v) for m, v in zip(measures, item.get("values", []))}
        rows.append(PxRow(key=key, labels=labels, values=values))
    return rows


class PxWebClient:
    def __init__(self, base_url: str, transport: Transport, provider: str):
        self.base = base_url.rstrip("/") + "/"
        self.transport = transport
        self.provider = provider

    def table_url(self, path: str) -> str:
        return self.base + path.lstrip("/")

    def list(self, path: str = "") -> list[dict]:
        url = self.table_url(path)
        out = self.transport.get_json(url)
        if not isinstance(out, list):
            raise ConnectorError(self.provider, "folder listing is not a list", url=url)
        return out

    def metadata(self, path: str) -> PxTable:
        url = self.table_url(path)
        return parse_metadata(url, self.transport.get_json(url))

    def query(self, path: str, selection: dict[str, Iterable[str] | str],
              table: PxTable | None = None) -> tuple[PxTable, list[PxRow], dict]:
        table = table or self.metadata(path)
        cells = estimate_cells(table, selection)
        debug("%s query %s cells~%d selection=%s", self.provider, path, cells, selection)
        if cells > MAX_CELLS:
            raise ConnectorError(self.provider, f"query would return ~{cells} cells (limit {MAX_CELLS})",
                                 url=table.url, hint="Narrow the selection (fewer years, regions or crops).")
        body = build_query(selection)
        payload = self.transport.post_json(table.url, body)
        return table, parse_rows(table, payload, table.url), payload
