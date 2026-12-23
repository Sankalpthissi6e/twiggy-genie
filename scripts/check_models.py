"""Checks each AI model once: does the key work, and can it call a tool?

Run with:  python -m scripts.check_models
"""

import asyncio
import os
import time

from dotenv import load_dotenv
from langchain_core.messages import HumanMessage

from backend.agent.models import DEFAULT_MODELS, _build

TOOL = {"type": "function", "function": {
    "name": "find_food", "description": "Search for a dish",
    "parameters": {"type": "object", "properties": {"dish": {"type": "string"}},
                   "required": ["dish"]}}}


async def main() -> None:
    load_dotenv()
    for spec in (os.getenv("GENIE_MODELS") or DEFAULT_MODELS).split(","):
        built = _build(spec)
        if built is None:
            print(f"SKIP - {spec} (no key in .env)")
            continue
        began = time.monotonic()
        try:
            async with asyncio.timeout(30):
                answer = await built[1].bind_tools([TOOL]).ainvoke(
                    [HumanMessage("Find me a masala dosa. Use the tool.")])
            ok = bool(answer.tool_calls)
            detail = f"{time.monotonic() - began:.1f} s" if ok else "answered, but used no tool"
        except Exception as error:
            ok, detail = False, f"{type(error).__name__}: {str(error)[:200]}"
        print("PASS" if ok else "FAIL", "-", spec.strip(), "-", detail)


if __name__ == "__main__":
    asyncio.run(main())
