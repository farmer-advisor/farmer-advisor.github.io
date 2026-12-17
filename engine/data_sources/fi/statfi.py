"""Statistics Finland (Tilastokeskus) StatFin tables, through its PxWeb API.

What it gives the advisor: price indices for farm inputs (fertiliser, energy, seed, feed) and for farm
products, so cost advice ("is it worth one more irrigation?") can use current Finnish prices instead of
fixed guesses. Agricultural production volumes are Luke's job, see ``luke.py``.

Endpoint  https://pxdata.stat.fi/PxWeb/api/v1/{en|fi|sv}/StatFin/   (checked 2026-12-17)
Limits    30 queries per 10 seconds, about 100,000 cells per query.
Licence   CC BY 4.0. Credit "Source: Statistics Finland" plus the table name.
Tables    ttohi/statfin_ttohi_pxt_11h6.px  Index of purchase prices of the means of agricultural production
          (2000=100), quarterly 1995Q1 onward. Statistics Finland renames table files now and then; use
          ``StatFinConnector.find_tables`` to look up the current file when a path stops working.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Optional

from ._shared import CC_BY_4, ConnectorError, Licence, Provenance, SourceResult, Transport, default_transport, guarded
from .pxweb import PxWebClient

BASE = "https://pxdata.stat.fi/PxWeb/api/v1/{lang}/StatFin/"
LICENCE = Licence("CC BY 4.0", CC_BY_4, "Source: Statistics Finland")
INPUT_PRICE_TABLE = "ttohi/statfin_ttohi_pxt_11h6.px"


@dataclass
class IndexPoint:
    period: str
    itemCode: str
    item: str
    measure: str
    value: Optional[float]


class StatFinConnector:
    def __init__(self, transport: Transport | None = None, lang: str = "en"):
        self.px = PxWebClient(BASE.format(lang=lang), transport or default_transport("statfi"), "statfi")

    def find_tables(self, folder: str, text: str = "") -> SourceResult[list[dict]]:
        """List tables in a StatFin folder (e.g. 'ttohi'), optionally filtered by words in the title."""
        def run():
            items = [i for i in self.px.list(folder) if i.get("type") == "t"]
            if text:
                items = [i for i in items if text.casefold() in i.get("text", "").casefold()]
            return SourceResult(items, Provenance.build(LICENCE, source="Statistics Finland",
                                                        dataset=f"StatFin/{folder}", url=self.px.table_url(folder)))
        return guarded("statfi", run)

    def input_price_index(self, items: Iterable[str] | None = None,
                          last_periods: int = 8) -> SourceResult[list[IndexPoint]]:
        """Farm input price index. ``items`` matches item names, e.g. ['fertilisers', 'energy']."""
        def run():
            table = self.px.metadata(INPUT_PRICE_TABLE)
            time_var = next((v for v in table.variables if v.time), None)
            if time_var is None:
                raise ConnectorError("statfi", "table has no time variable", url=table.url)
            item_var = next((v for v in table.variables if not v.time and len(v.values) > 10), None)
            if item_var is None:
                raise ConnectorError("statfi", "cannot find the item classification", url=table.url)
            selection: dict = {time_var.code: time_var.values[-last_periods:]}
            if items:
                chosen = []
                for w in items:
                    hits = [c for c, t in zip(item_var.values, item_var.valueTexts) if w.casefold() in t.casefold()]
                    if not hits:
                        raise ConnectorError("statfi", f"no item matches {w!r}", url=table.url,
                                             hint=f"Some items: {item_var.valueTexts[:12]}")
                    chosen.extend(h for h in hits if h not in chosen)
                selection[item_var.code] = chosen
            else:
                selection[item_var.code] = item_var.values[:1]
            for v in table.variables:  # every other variable: take all (they are the measures)
                selection.setdefault(v.code, "*")
            table, rows, payload = self.px.query(INPUT_PRICE_TABLE, selection, table=table)
            other = [v.code for v in table.variables if v.code not in (time_var.code, item_var.code)]
            out = []
            for r in rows:
                for _, value in r.values.items():
                    out.append(IndexPoint(period=r.key[time_var.code], itemCode=r.key[item_var.code],
                                          item=r.labels[item_var.code],
                                          measure=" / ".join(r.labels.get(c, "") for c in other if c in r.labels),
                                          value=value))
            return SourceResult(out, Provenance.build(LICENCE, source="Statistics Finland",
                                                      dataset=table.title or INPUT_PRICE_TABLE, url=table.url,
                                                      payload=payload))
        return guarded("statfi", run)
