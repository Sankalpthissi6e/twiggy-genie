"""Saves the current tool schemas. Run only when a schema change is intended (prd.md section 7).

Run with:  python -m contracts.save
"""

import asyncio
import json
from pathlib import Path

from backend.mcp_server.server import mcp

FILE = Path(__file__).parent / "mcp_tools.json"


def current() -> list[dict]:
    tools = asyncio.run(mcp.list_tools())
    return [tool.model_dump(mode="json", include={"name", "inputSchema", "outputSchema"})
            for tool in tools]


if __name__ == "__main__":
    FILE.write_text(json.dumps(current(), indent=2) + "\n", encoding="utf-8")
    print(f"Saved {len(current())} tool schemas.")
