"""The guide's HTML comments (docs/guide.md) must not reach the docs site as they are."""

import importlib.util
from pathlib import Path

_spec = importlib.util.spec_from_file_location(
    "copy_docs", Path(__file__).parents[2] / "scripts" / "copy_docs.py"
)
assert _spec and _spec.loader
copy_docs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(copy_docs)


def test_html_comment_becomes_mdx_comment():
    source = "Text\n<!-- example: skip needs a microphone -->\n```python\nx = 1\n```\n"
    assert copy_docs.html_comments_to_mdx(source) == (
        "Text\n{/* example: skip needs a microphone */}\n```python\nx = 1\n```\n"
    )


def test_content_without_comments_is_unchanged():
    source = "# Title\n\nNo comments here.\n"
    assert copy_docs.html_comments_to_mdx(source) == source
