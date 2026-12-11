#!/usr/bin/env python3
"""
Script to copy generated documentation files to the docs repository.

Usage:
    python scripts/copy_docs.py <sdk_root> <docs_root>

Example:
    python scripts/copy_docs.py . ../docs
    python scripts/copy_docs.py sdk docs  # In CI context
"""

from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path
from typing import Callable


def add_frontmatter(content: str, title: str, description: str, icon: str) -> str:
    """
    Add Mintlify frontmatter to markdown content.

    Args:
        content: Original markdown content
        title: Page title
        description: Page description
        icon: Icon name

    Returns:
        Content with frontmatter prepended
    """
    frontmatter = f"""---
title: "{title}"
description: "{description}"
icon: "{icon}"
---

"""
    return frontmatter + content


def html_comments_to_mdx(content: str) -> str:
    """
    Rewrite HTML comments as MDX comments.

    MDX does not accept ``<!-- ... -->``: a page that contains one does not
    build. The guide (docs/guide.md) carries such comments (the markers of the docs
    repository's examples check), so they are rewritten as ``{/* ... */}``,
    which MDX accepts and that check reads the same way.

    Args:
        content: Markdown content

    Returns:
        Content with every HTML comment rewritten as an MDX comment
    """
    return re.sub(
        r"<!--(.*?)-->",
        lambda m: "{/*" + m.group(1).replace("*/", "* /") + "*/}",
        content,
        flags=re.DOTALL,
    )


# HTML that the pages may carry on purpose: pydoc-markdown's anchors and the
# README's logo. Any other "<" is text.
_HTML_TAG = re.compile(
    r"</?(?:a|picture|source|img|br|p|div|sup|sub|kbd|span)(?=[\s/>])[^<>]*>"
)
# MDX has no indented code blocks, so a fence counts at any indentation, in a
# block quote and after a list marker (the examples in docstrings sit inside
# list items).
_FENCE = re.compile(r"^[\s>]*(?:(?:[-*+]|\d+[.)])\s+)?(`{3,}|~{3,})")


def _escape_text(text: str) -> str:
    """Escape one paragraph of Markdown, leaving its code spans as they are."""
    out: list[str] = []
    i = 0
    while i < len(text):
        c = text[i]
        if c == "\\" and i + 1 < len(text):
            out.append(text[i : i + 2])
            i += 2
        elif c == "`":
            run = len(text) - i - len(text[i:].lstrip("`"))
            closing = re.compile(r"(?<!`)" + "`" * run + r"(?!`)")
            end = closing.search(text, i + run)
            if end:
                out.append(text[i : end.end()])
                i = end.end()
            else:
                out.append("`" * run)
                i += run
        elif c in "{}":
            out.append("\\" + c)
            i += 1
        elif c == "<":
            if text.startswith("<!--", i):
                end = text.find("-->", i)
                end = len(text) if end < 0 else end + 3
                out.append(text[i:end])
                i = end
                continue
            link = re.compile(r"<(https?://[^\s<>]+)>").match(text, i)
            if link and text.endswith("](", 0, i):
                # The destination of a Markdown link, [text](<url>): MDX reads
                # it as Markdown.
                out.append(link.group(0))
                i = link.end()
                continue
            tag = _HTML_TAG.match(text, i)
            if link:
                url = link.group(1)
                label = url.replace("{", "\\{").replace("}", "\\}")
                out.append(f"[{label}](<{url}>)")
                i = link.end()
            elif tag:
                out.append(tag.group(0))
                i = tag.end()
            else:
                out.append("\\<")
                i += 1
        else:
            out.append(c)
            i += 1
    return "".join(out)


def escape_mdx(content: str) -> str:
    """
    Escape the characters that MDX reads as code in Markdown text.

    The pages are written as Markdown but published as MDX, where ``{...}`` is
    a JavaScript expression and ``<name>`` a component. Docstrings say
    ``{{placeholders}}``, ``{agent_id}`` and ``<provider_key>``: as they are,
    the page does not compile, and the docs site drops parts of it. Outside
    code blocks and code spans, ``{`` and ``}`` become ``\\{`` and ``\\}``, and
    a ``<`` that starts no allowed HTML tag becomes ``\\<``; ``<https://...>``
    becomes a Markdown link. Code is left as it is.

    Args:
        content: Markdown content

    Returns:
        Content that MDX reads as the same text
    """
    lines = content.split("\n")
    out: list[str] = []
    text: list[str] = []
    fence: str | None = None

    def flush() -> None:
        # A code span does not cross a blank line, so each paragraph is one unit.
        paragraph: list[str] = []
        for line in text + [""]:
            if line.strip():
                paragraph.append(line)
            else:
                if paragraph:
                    out.extend(_escape_text("\n".join(paragraph)).split("\n"))
                    paragraph = []
                out.append(line)
        out.pop()
        text.clear()

    for line in lines:
        m = _FENCE.match(line)
        if fence is None:
            # A backtick fence cannot have a backtick after it on its line:
            # ```x``` is a code span in a paragraph.
            if m and not (m.group(1)[0] == "`" and "`" in line[m.end() :]):
                flush()
                fence = m.group(1)
                out.append(line)
            else:
                text.append(line)
        else:
            out.append(line)
            if (
                m
                and m.group(1)[0] == fence[0]
                and len(m.group(1)) >= len(fence)
                and not line[m.end() :].strip()
            ):
                fence = None
    flush()
    return "\n".join(out)


_HEADING = re.compile(r"^ {0,3}(#{1,6})[ \t]+(.+?)(?:[ \t]+#+)?[ \t]*$")
_PLAIN_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_FRAGMENT_LINK = re.compile(r"\]\(#([^)\s]+)\)")


def _heading_text(heading: str) -> str:
    """The text of a Markdown heading, without code-span, link and emphasis marks."""
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", heading)
    return re.sub(r"`|\*+|(?<!\w)_+|_+(?!\w)", "", text).strip()


def github_slug(heading: str) -> str:
    """
    The id GitHub gives a heading: lower case, every character that is not a
    letter, digit, ``_``, ``-`` or space dropped, each space made ``-``.
    "Upgrading from 2025.x" -> "upgrading-from-2025x".
    """
    text = _heading_text(heading).lower()
    return re.sub(r"[^\w\- ]", "", text).replace(" ", "-")


def mintlify_slug(heading: str) -> str:
    """
    The id docs.fish.audio (Mintlify) gives a heading: lower case, each run of
    characters that are not a letter, digit, ``_`` or apostrophe made one
    ``-``, with none at the ends; an apostrophe is kept as ``’``.
    "Upgrading from 2025.x" -> "upgrading-from-2025-x",
    "Agent events: `agent-event`" -> "agent-events-agent-event".
    Read from the ids on the live site, 2026-12.
    """
    text = _heading_text(heading).lower().replace("'", "’")
    return re.sub(r"[^\w’]+", "-", text).strip("-")


def headings(content: str) -> list[str]:
    """The ATX headings of a Markdown page, leaving out ``#`` lines in code blocks."""
    found: list[str] = []
    fence: str | None = None
    for line in content.split("\n"):
        m = _PLAIN_FENCE.match(line)
        if fence is None:
            if m:
                fence = m.group(1)
            elif h := _HEADING.match(line):
                found.append(h.group(2))
        elif m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence):
            fence = None
    return found


def fragment_links_to_mintlify(content: str) -> str:
    """
    Point the page's own ``](#heading)`` links at the ids the docs site gives.

    The guide (docs/guide.md) is read on GitHub and on docs.fish.audio, and the
    two give some headings different ids: "Upgrading from 2025.x" is
    ``#upgrading-from-2025x`` on GitHub and ``#upgrading-from-2025-x`` on the
    docs site. The guide links by the GitHub id; here each such link becomes
    the docs site's id of the same heading. A link to no heading of the page
    stops the copy, so a broken link does not reach the site.

    Args:
        content: Markdown content whose fragment links use GitHub ids

    Returns:
        Content whose fragment links use the docs site's ids

    Raises:
        ValueError: A fragment link names no heading of the page
    """
    ids = {github_slug(h): mintlify_slug(h) for h in headings(content)}
    missing = sorted({f for f in _FRAGMENT_LINK.findall(content) if f not in ids})
    if missing:
        raise ValueError(
            "links to no heading of the page: " + ", ".join(f"#{f}" for f in missing)
        )
    return _FRAGMENT_LINK.sub(lambda m: f"](#{ids[m.group(1)]})", content)


def copy_file_with_extension_change(
    source: Path, dest_dir: Path, new_extension: str = ".mdx"
) -> None:
    """
    Copy a single file to destination directory with extension change.

    Args:
        source: Source file path
        dest_dir: Destination directory
        new_extension: New file extension (default: .mdx)
    """
    if not source.exists():
        print(f"Warning: {source} does not exist")
        return

    dest = dest_dir / source.with_suffix(new_extension).name
    shutil.copy2(source, dest)
    print(f"  ✓ {source.name} -> {dest.name}")


def copy_files_from_directory(
    source_dir: Path, dest_dir: Path, pattern: str = "*.md", new_extension: str = ".mdx"
) -> None:
    """
    Copy all files matching pattern from source directory to destination with extension change.

    Args:
        source_dir: Source directory
        dest_dir: Destination directory
        pattern: File pattern to match (default: *.md)
        new_extension: New file extension (default: .mdx)
    """
    if not source_dir.exists():
        print(f"Warning: {source_dir} does not exist")
        return

    print(f"Copying files from {source_dir} to {dest_dir}")
    for file in sorted(source_dir.glob(pattern)):
        dest = dest_dir / file.with_suffix(new_extension).name
        dest.write_text(escape_mdx(file.read_text(encoding="utf-8")), encoding="utf-8")
        print(f"  ✓ {file.name} -> {dest.name}")


def copy_file_with_transformation(
    source: Path,
    dest_dir: Path,
    transform_fn: Callable[[str], str],
    new_extension: str = ".mdx",
    dest_filename: str | None = None,
) -> None:
    """
    Copy a file with content transformation.

    Args:
        source: Source file path
        dest_dir: Destination directory
        transform_fn: Function to transform file content
        new_extension: New file extension (default: .mdx)
        dest_filename: Optional custom destination filename (without extension)
    """
    if not source.exists():
        print(f"Warning: {source} does not exist")
        return

    if dest_filename:
        dest = dest_dir / f"{dest_filename}{new_extension}"
    else:
        dest = dest_dir / source.with_suffix(new_extension).name

    content = source.read_text(encoding="utf-8")
    transformed_content = transform_fn(content)
    dest.write_text(transformed_content, encoding="utf-8")
    print(f"  ✓ {source.name} -> {dest.name} (transformed)")


def copy_docs(sdk_root: Path, docs_root: Path) -> None:
    """
    Copy generated documentation files to the docs repository.

    Args:
        sdk_root: Root directory of the fish-audio-python SDK
        docs_root: Root directory of the docs repository
    """
    # Source paths
    build_dir = sdk_root / "build" / "docs" / "content"
    fishaudio_dir = build_dir / "fishaudio"
    index_file = build_dir / "index.md"

    # Destination path (flat structure - all files go to the same directory)
    python_sdk_dir = docs_root / "api-reference" / "sdk" / "python"

    # Create destination directory
    python_sdk_dir.mkdir(parents=True, exist_ok=True)

    # Copy fishaudio module reference files
    copy_files_from_directory(fishaudio_dir, python_sdk_dir)

    # Copy index.md to python directory as overview.mdx with frontmatter
    copy_file_with_transformation(
        index_file,
        python_sdk_dir,
        lambda content: add_frontmatter(
            html_comments_to_mdx(escape_mdx(fragment_links_to_mintlify(content))),
            title="Overview",
            description="Fish Audio Python SDK for text-to-speech and voice cloning",
            icon="python",
        ),
        dest_filename="overview",
    )

    print("\nDocumentation copy completed successfully!")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Copy generated documentation files to the docs repository"
    )
    parser.add_argument(
        "sdk_root",
        type=Path,
        help="Root directory of the fish-audio-python SDK",
    )
    parser.add_argument(
        "docs_root",
        type=Path,
        help="Root directory of the docs repository",
    )

    args = parser.parse_args()

    # Validate paths
    if not args.sdk_root.exists():
        parser.error(f"SDK root directory does not exist: {args.sdk_root}")

    if not args.docs_root.exists():
        parser.error(f"Docs root directory does not exist: {args.docs_root}")

    copy_docs(args.sdk_root, args.docs_root)


if __name__ == "__main__":
    main()
