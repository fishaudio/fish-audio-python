"""The API reference is built from the docstrings by pydoc-markdown, whose
Google processor starts a new entry at any line of an Args, Attributes or
Raises section that reads as ``name: text``. A continuation line of that form
shows up in the reference as an entry that does not exist."""

import ast
import re
from pathlib import Path

import fishaudio

SRC = Path(fishaudio.__file__).parent
SECTIONS = ("Args:", "Arguments:", "Attributes:", "Raises:")
# The forms of an entry in pydoc_markdown/contrib/processors/google.py.
ENTRY = re.compile(r"^\S+:\s+\S|^\S+\s+\([^)]+\):\s+\S|^\S+\s+--\s+\S")


def continuations_read_as_entries(doc: str) -> list[str]:
    found, section, entry_indent = [], False, None
    for line in doc.splitlines():
        text = line.strip()
        if not text:
            continue
        indent = len(line) - len(line.lstrip())
        if text in SECTIONS:
            section, entry_indent = True, None
        elif not section:
            continue
        elif entry_indent is None:
            entry_indent = indent
        elif indent < entry_indent:
            section = text in SECTIONS
            entry_indent = None
        elif indent > entry_indent and ENTRY.match(text):
            found.append(text)
    return found


def test_no_continuation_line_reads_as_an_entry() -> None:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(
                node,
                (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef),
            ):
                doc = ast.get_docstring(node, clean=False)
                for text in continuations_read_as_entries(doc or ""):
                    found.append(f"{path.relative_to(SRC)}: {text}")
    assert found == []


def test_the_check_sees_a_continuation_that_reads_as_an_entry() -> None:
    doc = """Do it.

    Args:
        mode: How. `legacy` (the default for tools from before this field
            existed): no check.
        other: Fine
    """
    assert continuations_read_as_entries(doc) == ["existed): no check."]
