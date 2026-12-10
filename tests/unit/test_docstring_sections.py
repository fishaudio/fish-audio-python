"""The API reference is built from the docstrings by pydoc-markdown. Its Google
processor reads a docstring line by line: after a section heading such as
``Args:`` every line until the next heading is matched against its entry
patterns, whatever its indentation, and a match starts a new entry. Only fenced
code is skipped. A continuation line that matches shows up in the reference as
an entry that does not exist."""

import ast
from pathlib import Path

from pydoc_markdown.contrib.processors.google import GoogleProcessor

import fishaudio

# The sections whose every line at the entries' indentation must be an entry.
ENTRY_SECTIONS = {
    heading
    for heading, kind in GoogleProcessor._keywords_map.items()
    if kind in ("Arguments", "Attributes", "Raises")
}

SRC = Path(fishaudio.__file__).parent


def false_entries(doc: str) -> list[str]:
    """Lines the processor reads as an entry although they are not written at
    the indentation of the section's entries, and, in the sections of
    arguments, attributes and exceptions, entries it does not read as one."""
    found: list[str] = []
    section, entry_indent, in_code = None, None, False
    for line in doc.split("\n"):
        if line.lstrip().startswith("```"):
            in_code = not in_code
            continue
        text = line.strip()
        if in_code or not text:
            continue
        if text in GoogleProcessor._keywords_map:
            section, entry_indent = text, None
            continue
        if section is None:
            continue
        indent = len(line) - len(line.lstrip())
        if entry_indent is None:
            entry_indent = indent
        matched = any(p.match(text) for p in GoogleProcessor._param_res)
        stray = matched and indent != entry_indent
        unread = not matched and indent == entry_indent and section in ENTRY_SECTIONS
        if stray or unread:
            found.append(text)
    return found


def docstrings(tree: ast.AST) -> list[str]:
    """Every docstring pydoc-markdown renders: of modules, classes and
    functions, and of attributes (a string right after an assignment)."""
    docs = []
    for node in ast.walk(tree):
        if isinstance(
            node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)
        ):
            docs.append(ast.get_docstring(node, clean=False) or "")
        body = getattr(node, "body", None)
        if isinstance(body, list):
            for before, after in zip(body, body[1:]):
                if (
                    isinstance(before, (ast.Assign, ast.AnnAssign))
                    and isinstance(after, ast.Expr)
                    and isinstance(after.value, ast.Constant)
                    and isinstance(after.value.value, str)
                ):
                    docs.append(after.value.value)
    return docs


def test_no_docstring_line_becomes_a_false_entry() -> None:
    found = []
    for path in sorted(SRC.rglob("*.py")):
        for doc in docstrings(ast.parse(path.read_text(encoding="utf-8"))):
            found += [f"{path.relative_to(SRC)}: {t}" for t in false_entries(doc)]
    assert found == []


def test_attribute_docstrings_are_read() -> None:
    tree = ast.parse('''
class Config:
    mode: str
    """How.

    Args:
        legacy: from before this field
            existed): no check.
    """
''')
    assert [t for d in docstrings(tree) for t in false_entries(d)] == [
        "existed): no check."
    ]


def test_a_continuation_that_matches_is_found() -> None:
    doc = """Do it.

    Args:
        mode: How. `legacy` (the default for tools from before this field
            existed): no check.
        other: Fine
    """
    assert false_entries(doc) == ["existed): no check."]


def test_a_dedented_line_after_the_entries_is_found() -> None:
    doc = """Do it.

    Args:
        mode: How.

    Note: the processor keeps reading the section here.
    """
    assert false_entries(doc) == ["Note: the processor keeps reading the section here."]


def test_an_entry_the_processor_does_not_read_is_found() -> None:
    doc = """Do it.

    Args:
        parameters:
            https://example.org/schema/v4 Note: applies to all tools.

    Raises:
        APIError, APIConnectionError: When it fails.
    """
    assert false_entries(doc) == [
        "parameters:",
        "APIError, APIConnectionError: When it fails.",
    ]


def test_fenced_code_is_skipped() -> None:
    doc = """Do it.

    Example:
        Call it so.

        ```yaml
            retries: 3
        ```
    """
    assert false_entries(doc) == []
