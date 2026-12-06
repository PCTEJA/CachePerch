from pathlib import Path
import ast
import sys

root = Path(__file__).resolve().parent
cases = {
    "pluggy": ("src/pluggy/_result.py", 100, [("Result",)]),
    "click": ("src/click/testing.py", 134, [("_NamedTextIOWrapper",), ("CliRunner", "isolation")]),
}
for name, (source, focus, scopes) in cases.items():
    code = (root / name / source).read_text()
    lines = code.splitlines()
    simple = "\n".join(lines[focus - 13:focus + 10])
    tree = ast.parse(code)
    relevant = []
    for scope in scopes:
        node = tree
        for symbol in scope:
            node = next(item for item in node.body if getattr(item, "name", None) == symbol)
        relevant.append("\n".join(lines[node.lineno - 1:node.end_lineno]))
    trace = (root / f"{name}.failure").read_text().replace(str(root) + "/", "")
    test = (root / f"check_{name}.py").read_text()
    for condition, excerpt in (("nearby", simple), ("handpicked", "\n\n".join(relevant))):
        (root / f"{name}.{condition}.prompt").write_text(
            f"""Fix a Python library regression in {source}. Preserve other behavior and do not edit tests.
Return a JSON object with an edits array. Each edit has old and new strings containing exact
Python source lines, including indentation, and old must appear exactly once in the existing
file. Use short, unambiguous replacements. Do not add commentary. An empty array means you
cannot safely fix it from what is given. Example (unrelated): {{"edits":[{{"old":"    return 0","new":"    return 1"}}]}}

Read-only reproduction and compatibility checks:
{test}
Observed failure:
{trace}
Code excerpts from {source}:
{excerpt}
""")
