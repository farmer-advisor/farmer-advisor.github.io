"""search_location. Spec: spec/agent/tools/02-search-location.md"""
from pydantic import Field

from ..contract import QUESTIONS, Tool, ToolInput, ToolResult, needs_input


class SearchLocation(Tool):
    name = "search_location"
    title = "Find a location"
    description = ("Turns a place name, ZIP code or address into coordinates. Returns up to five candidates. "
                   "If more than one fits, ask the user which one. Places outside the covered region are not returned.")

    class Input(ToolInput):
        query: str = Field(min_length=2, max_length=200, description="The place as the user wrote it.")

    def run(self, args, services):
        places = [p for p in services.find_places(args.query.strip()) if services.covered(p["lat"], p["lon"])][:5]
        if not places:
            return needs_input([{"field": "query", "message": "No match in the covered region. " + QUESTIONS["query"]}])
        names = ", ".join(p["label"] for p in places)
        summary = f"Found {names}." if len(places) == 1 else f"Found {len(places)} places: {names}. Ask which one is meant."
        return ToolResult(status="ok", summary=summary, data={"places": places})
