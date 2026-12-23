"""Fails if code breaks the architecture rules in prd.md section 2.2."""

import ast
from pathlib import Path

BACKEND = Path(__file__).parents[1] / "backend"

FORBIDDEN = {
    "agent": ["services", "db", "rest", "mcp_server"],  # A1
    "rest": ["db", "agent"],                            # A2, A3
    "mcp_server": ["db", "agent"],                      # A2, A3
    "services": ["rest", "mcp_server", "agent"],        # A4
    "db": ["services", "rest", "mcp_server", "agent"],
}


def imports(file: Path) -> list[str]:
    names = []
    for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            names += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            names += [f"{node.module}.{alias.name}" for alias in node.names]
    return names


def test_no_forbidden_imports():
    problems = []
    for folder, banned in FORBIDDEN.items():
        for file in (BACKEND / folder).rglob("*.py"):
            for name in imports(file):
                if any(f"{name}.".startswith(f"backend.{b}.") for b in banned):
                    problems.append(f"{folder}/{file.name} imports {name}")
    assert problems == []
