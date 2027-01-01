"""A small invented desk. Its answer shapes are ours, not Sim Hours'."""

from desk.mcp import McpError


class FakeDesk:
    def __init__(self):
        self.calls, self.fail = [], {}  # fail: tool -> how many calls still go wrong
        self.limits = {"B01": 1000, "B02": 2000}

    def tools(self):
        one = lambda name: {"type": "object", "required": [name]}
        return [{"name": "credit_read_file", "inputSchema": one("borrower")},
                {"name": "credit_read_statement", "inputSchema": one("borrower_id")},
                {"name": "credit_read_page", "inputSchema": one("page")}]

    def ask(self, tool, arguments, timeout=30):
        self.calls.append((tool, arguments))
        if self.fail.get(tool):
            self.fail[tool] -= 1
            raise McpError("ReadTimeout")
        if tool == "credit_read_desk":
            return {"borrowers": [{"id": b, "limit": n} for b, n in self.limits.items()]}, False
        if tool == "credit_set_limit":
            self.limits[arguments["borrower"]] = arguments["limit"]
        worth = {"valued_last_year": 900, "notes": "as credit_read_file says"} if tool == "credit_read_file" else {}
        return {"said": f"{tool} {sorted(map(str, arguments.values()))}", **worth}, False
