"""Regenerate the endpoint table in docs/API_DOCUMENTATION.md from the route decorators in the code.

Usage: python3 tools/gen_api_doc.py      (rewrites the block between the GENERATED markers)
"""
import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "ecommerce-gateway" / "sale-fox-backend-main"
DOC = ROOT / "docs" / "API_DOCUMENTATION.md"
ROUTE_RE = re.compile(r'@(app|routes)\.(get|post|put|delete)\("([^"]+)"[^)]*\)\s*\n(?:\s*@[^\n]+\n)*\s*def (\w+)\(')


def docstrings(path: Path) -> dict:
    out = {}
    for node in ast.walk(ast.parse(path.read_text())):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            out[node.name] = (ast.get_docstring(node) or "").split("\n")[0]
    return out


def rows():
    found = []
    for path, prefix in ((BACKEND / "app.py", ""), (BACKEND / "automation" / "unified_automation.py", "/api/automation/<store>")):
        docs = docstrings(path)
        for m in ROUTE_RE.finditer(path.read_text()):
            route = (prefix if m.group(1) == "routes" else "") + m.group(3)
            found.append((route, m.group(2).upper(), m.group(4), docs.get(m.group(4), ""), path.name))
    return found


def main():
    table = ["| Method | Path | Handler | Source |", "|---|---|---|---|"]
    for route, method, fn, doc, src in rows():
        table.append(f"| {method} | `{route}` | `{fn}`{' — ' + doc if doc else ''} | {src} |")
    block = "<!-- GENERATED:routes -->\n" + "\n".join(table) + "\n<!-- /GENERATED:routes -->"
    text = DOC.read_text()
    text = re.sub(r"<!-- GENERATED:routes -->.*?<!-- /GENERATED:routes -->", block, text, flags=re.S)
    DOC.write_text(text)
    print(f"{len(table) - 2} routes written to {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
