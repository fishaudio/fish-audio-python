"""The guide's HTML comments (docs/guide.md) must not reach the docs site as they are."""

import importlib.util
import re
from pathlib import Path

from docspec import get_member
from docspec_python import parse_python_module
from pydoc_markdown import PydocMarkdown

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


# Heading -> id pairs read from docs.fish.audio pages, 2026-12.
_MINTLIFY_IDS = [
    ("Upgrading from 2025.x", "upgrading-from-2025-x"),
    ("Voice agents: when the reply pauses", "voice-agents-when-the-reply-pauses"),
    ("Create the template's tests", "create-the-template’s-tests"),
    ("What `total_timeout_ms` covers", "what-total_timeout_ms-covers"),
    ("`client_tool.call`", "client_tool-call"),
    (
        "Tool lifecycle: `tool.started`, `tool.completed`, `tool.failed`",
        "tool-lifecycle-tool-started-tool-completed-tool-failed",
    ),
    ("`useConversation(defaults?, options?)`", "useconversation-defaults-options"),
    ("1. Decide what can go wrong", "1-decide-what-can-go-wrong"),
    ("Detach vs. delete", "detach-vs-delete"),
    ("Install (Expo)", "install-expo"),
]


def test_mintlify_slug_matches_the_docs_site():
    for heading, expected in _MINTLIFY_IDS:
        assert copy_docs.mintlify_slug(heading) == expected, heading


def test_github_slug():
    assert copy_docs.github_slug("Upgrading from 2025.x") == "upgrading-from-2025x"
    assert copy_docs.github_slug("Text-to-Speech") == "text-to-speech"
    assert copy_docs.github_slug("Create the template's tests") == (
        "create-the-templates-tests"
    )


def test_fragment_links_take_the_docs_site_ids():
    source = (
        "[Up](#upgrading-from-2025x) · [Q](#quick-start)\n\n"
        "```bash\n# Not a heading\n```\n\n"
        "## Quick Start\n\n## Upgrading from 2025.x\n"
    )
    assert copy_docs.fragment_links_to_mintlify(source) == source.replace(
        "(#upgrading-from-2025x)", "(#upgrading-from-2025-x)"
    )


def test_fragment_link_to_no_heading_stops_the_copy():
    source = "[Gone](#not-here) [Code](#not-a-heading)\n\n```\n# Not a heading\n```\n"
    try:
        copy_docs.fragment_links_to_mintlify(source)
    except ValueError as e:
        assert "#not-a-heading" in str(e) and "#not-here" in str(e)
    else:
        raise AssertionError("expected ValueError")


_ROOT = Path(__file__).parents[2]
_GUIDE = (_ROOT / "docs" / "guide.md").read_text(encoding="utf-8")


def test_reference_keeps_inherited_methods_under_public_names(monkeypatch):
    monkeypatch.chdir(_ROOT)
    config = PydocMarkdown()
    config.load_config("pyproject.toml")
    core = _ROOT / "src" / "fishaudio" / "core"
    pages = parse_python_module(
        core / "pagination.py", module_name="fishaudio.core.pagination"
    )
    private = parse_python_module(core / "_sse.py", module_name="fishaudio.core._sse")
    modules = [pages, private]
    copy_docs.document_pages(pages)
    config.process(modules)

    assert modules == [pages]
    assert get_member(pages, "_BasePage") is None
    for name in ("Page", "AsyncPage"):
        page = get_member(pages, name)
        assert page and page.docstring
        assert get_member(page, "to_dict").parent is page


def test_guide_links_reach_a_heading_on_github_and_on_the_docs_site():
    # On GitHub the guide is read as it is: every link names a GitHub id.
    out = copy_docs.fragment_links_to_mintlify(_GUIDE)
    # On the docs site the copy carries the site's ids.
    site_ids = {copy_docs.mintlify_slug(h) for h in copy_docs.headings(out)}
    links = copy_docs.fragment_links(out)
    assert links
    assert set(links) <= site_ids


def test_readme_links_into_the_guide_reach_a_heading():
    readme = (_ROOT / "README.md").read_text(encoding="utf-8")
    ids = {copy_docs.github_slug(h) for h in copy_docs.headings(_GUIDE)}
    fragments = re.findall(r"docs/guide\.md#([^)\s]+)", readme)
    assert fragments
    assert set(fragments) <= ids


def test_links_in_a_code_block_are_left_as_they_are():
    source = "## Up 2025.x\n\n```markdown\n[Gone](#gone) [Up](#up-2025x)\n```\n"
    assert copy_docs.fragment_links_to_mintlify(source) == source


def test_links_in_a_code_span_are_left_as_they_are():
    source = "## Up 2025.x\n\nWrite `[Gone](#gone)` or ``[Up](#up-2025x)``.\n"
    assert copy_docs.fragment_links_to_mintlify(source) == source


def test_code_span_on_one_line_does_not_open_a_code_block():
    source = "```x``` runs first.\n\n## Up 2025.x\n\n[Up](#up-2025x)\n"
    assert copy_docs.headings(source) == ["Up 2025.x"]
    assert copy_docs.fragment_links_to_mintlify(source) == source.replace(
        "(#up-2025x)", "(#up-2025-x)"
    )


def test_fence_with_text_after_it_does_not_close_the_block():
    source = "## Up 2025.x\n\n```\n``` not a close\n## In code\n[Gone](#gone)\n```\n"
    assert copy_docs.headings(source) == ["Up 2025.x"]
    assert copy_docs.fragment_links_to_mintlify(source) == source
