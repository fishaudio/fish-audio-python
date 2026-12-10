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


def test_mdx_code_in_docstring_text_is_escaped():
    # The docstrings that broke the Types page on the docs site.
    source = (
        "Default values for the {{placeholders}} in the configured text.\n"
        '"<provider_key>:<tool_name>" (for example "google_calendar:create_event")\n'
    )
    assert copy_docs.escape_mdx(source) == (
        "Default values for the \\{\\{placeholders\\}\\} in the configured text.\n"
        '"\\<provider_key>:\\<tool_name>" (for example "google_calendar:create_event")\n'
    )


def test_code_is_left_as_it_is():
    source = (
        "Path `PATCH /v1/agent/agents/{agent_id}/config` and ``{{x}}``, and `a\n"
        "{b}` over two lines.\n"
        "\n"
        "    ```python\n"
        '    print(f"{voices.total} <voices>")\n'
        "    ```\n"
    )
    assert copy_docs.escape_mdx(source) == source


def test_html_the_pages_carry_stays_html():
    source = (
        '<a id="fishaudio.types.voices"></a>\n'
        '<picture><source srcset="x.svg"><img alt="logo" src="y.svg"></picture>\n'
        "<!-- example: skip -->\n"
    )
    assert copy_docs.escape_mdx(source) == source


def test_autolink_becomes_markdown_link():
    assert copy_docs.escape_mdx("See <https://fish.audio/docs>.") == (
        "See [https://fish.audio/docs](<https://fish.audio/docs>)."
    )


def test_unclosed_backtick_does_not_hide_the_rest():
    assert copy_docs.escape_mdx("a ` b {c}") == "a ` b \\{c\\}"


def test_code_in_quotes_and_list_items_is_left_as_it_is():
    source = '> ~~~python\n> x = {"a": 1}\n> ~~~\n\n- ```python\n  y = {1}\n  ```\n\nAfter {z}\n'
    assert copy_docs.escape_mdx(source) == source.replace("After {z}", "After \\{z\\}")


def test_markdown_link_destination_is_kept():
    source = "[SDK](<https://fish.audio/docs>) and <a-token>"
    assert (
        copy_docs.escape_mdx(source)
        == "[SDK](<https://fish.audio/docs>) and \\<a-token>"
    )


def test_autolink_with_parentheses_keeps_its_destination():
    assert copy_docs.escape_mdx("<https://example.com/a)b>") == (
        "[https://example.com/a)b](<https://example.com/a)b>)"
    )


def test_code_span_on_one_line_is_no_fence():
    assert copy_docs.escape_mdx("```x``` is {a}\n\nAfter {b}") == (
        "```x``` is \\{a\\}\n\nAfter \\{b\\}"
    )


def test_braces_in_a_converted_link_label_are_escaped():
    assert copy_docs.escape_mdx("<https://example.com/{agent_id}>") == (
        "[https://example.com/\\{agent_id\\}](<https://example.com/{agent_id}>)"
    )
