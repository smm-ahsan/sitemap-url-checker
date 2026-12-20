#!/usr/bin/env python3
"""Sitemap URL Checker - offline SEO sitemap.xml and URL list auditor.

Reads a sitemap.xml file (``urlset`` or ``sitemapindex``) or a plain-text
URL list and reports common technical SEO URL problems:

* duplicate URLs
* non-HTTPS URLs
* URLs with query strings
* URLs with fragments
* URLs containing literal spaces
* URLs with uppercase letters in the path
* overly long URLs
* inconsistent trailing-slash pattern
* invalid URLs (missing scheme or host)

The tool is fully offline: it never makes a network request. It uses only
the Python standard library, so there is nothing to install.

Exit codes:
    0  Report produced (default mode), or no issues found in --strict mode.
    1  Issues found and --strict was given (useful for CI pipelines).
    2  The input file could not be read or parsed.
"""

from __future__ import annotations

import argparse
import json
import sys
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from urllib.parse import urlparse

DEFAULT_MAX_LENGTH = 100

# Issue categories, in report order, with human-readable labels.
CATEGORIES = [
    ("duplicate_urls", "Duplicate URLs"),
    ("non_https_urls", "Non-HTTPS URLs"),
    ("query_string_urls", "URLs with query strings"),
    ("fragment_urls", "URLs with fragments"),
    ("space_urls", "URLs with spaces"),
    ("uppercase_urls", "URLs with uppercase letters in the path"),
    ("long_urls", "Overly long URLs"),
    ("trailing_slash_urls", "Trailing-slash pattern inconsistencies"),
    ("invalid_urls", "Invalid URLs (missing scheme or host)"),
]


def _local_name(tag: str) -> str:
    """Return an XML tag name without its namespace, e.g. 'urlset'."""
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def parse_sitemap_xml(xml_text: str) -> list[str]:
    """Extract URLs from sitemap XML text.

    Handles both ``<urlset>`` documents (``<url><loc>`` entries) and
    ``<sitemapindex>`` documents (``<sitemap><loc>`` entries), with or
    without the standard sitemap namespace.

    Raises:
        ValueError: If the XML is malformed or the root element is neither
            ``urlset`` nor ``sitemapindex``.
    """
    try:
        root = ET.fromstring(xml_text)
    except ET.ParseError as exc:
        raise ValueError(f"could not parse XML: {exc}") from exc

    root_name = _local_name(root.tag)
    if root_name not in ("urlset", "sitemapindex"):
        raise ValueError(
            f"unexpected root element <{root_name}>; "
            "expected <urlset> or <sitemapindex>"
        )

    urls: list[str] = []
    for entry in root:
        if _local_name(entry.tag) not in ("url", "sitemap"):
            continue
        for child in entry:
            if _local_name(child.tag) == "loc" and child.text:
                url = child.text.strip()
                if url:
                    urls.append(url)
                break
    return urls


def parse_url_list(text: str) -> list[str]:
    """Extract URLs from a plain-text list, one URL per line.

    Blank lines and lines starting with ``#`` are ignored.
    """
    urls: list[str] = []
    for line in text.splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            urls.append(line)
    return urls


def extract_urls(path: Path, input_format: str = "auto") -> list[str]:
    """Read *path* and return the URLs it contains.

    ``input_format`` is ``"xml"``, ``"txt"`` or ``"auto"``. In auto mode the
    format is chosen from the file extension (``.xml`` / ``.txt``), falling
    back to sniffing whether the content starts with ``<``.
    """
    text = path.read_text(encoding="utf-8", errors="replace")

    fmt = input_format
    if fmt == "auto":
        suffix = path.suffix.lower()
        if suffix == ".xml":
            fmt = "xml"
        elif suffix in (".txt", ".list"):
            fmt = "txt"
        else:
            fmt = "xml" if text.lstrip().startswith("<") else "txt"

    if fmt == "xml":
        return parse_sitemap_xml(text)
    return parse_url_list(text)


def _trailing_slash_inconsistencies(urls: list[str]) -> list[str]:
    """Return URLs that break the majority trailing-slash pattern.

    Only "page" URLs are considered: the path is not the site root and the
    last path segment has no file extension (so ``/image.jpg`` and ``/``
    never count). If every eligible URL follows the same pattern there is
    nothing to report. Otherwise the minority pattern is flagged; on an
    exact tie the URLs *without* a trailing slash are flagged.
    """
    with_slash: list[str] = []
    without_slash: list[str] = []
    seen: set[str] = set()

    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        path = urlparse(url).path
        if path in ("", "/"):
            continue
        last_segment = path.rstrip("/").rsplit("/", 1)[-1]
        if "." in last_segment:  # looks like a file, e.g. page.html
            continue
        if path.endswith("/"):
            with_slash.append(url)
        else:
            without_slash.append(url)

    if not with_slash or not without_slash:
        return []
    if len(without_slash) <= len(with_slash):
        return without_slash
    return with_slash


def check_urls(urls: list[str], max_length: int = DEFAULT_MAX_LENGTH) -> dict:
    """Check *urls* and return a report dictionary.

    The report contains ``total_urls``, ``unique_urls``, ``issue_count``
    (total findings across all categories), ``has_issues`` and ``issues``,
    a mapping of category name to ``{"count": int, "urls": [...]}``.
    Each category lists every offending URL once, in first-seen order.
    """
    counts = Counter(urls)
    duplicates = [url for url in dict.fromkeys(urls) if counts[url] > 1]

    found: dict[str, list[str]] = {name: [] for name, _ in CATEGORIES}
    found["duplicate_urls"] = duplicates

    seen: set[str] = set()
    for url in urls:
        if url in seen:
            continue
        seen.add(url)
        parsed = urlparse(url)

        if not parsed.scheme or not parsed.netloc:
            found["invalid_urls"].append(url)
        elif parsed.scheme.lower() != "https":
            found["non_https_urls"].append(url)
        if parsed.query:
            found["query_string_urls"].append(url)
        if parsed.fragment:
            found["fragment_urls"].append(url)
        if " " in url or "\t" in url:
            found["space_urls"].append(url)
        if any(char.isupper() for char in parsed.path):
            found["uppercase_urls"].append(url)
        if len(url) > max_length:
            found["long_urls"].append(url)

    found["trailing_slash_urls"] = _trailing_slash_inconsistencies(urls)

    issues = {
        name: {"count": len(found[name]), "urls": found[name]}
        for name, _ in CATEGORIES
    }
    issue_count = sum(item["count"] for item in issues.values())

    return {
        "total_urls": len(urls),
        "unique_urls": len(counts),
        "max_length": max_length,
        "issue_count": issue_count,
        "has_issues": issue_count > 0,
        "issues": issues,
    }


def format_text_report(report: dict, source: str) -> str:
    """Render *report* as a plain-text report."""
    lines = [
        "Sitemap URL Checker Report",
        "==========================",
        f"Source: {source}",
        f"Total URLs: {report['total_urls']}",
        f"Unique URLs: {report['unique_urls']}",
        f"Max URL length: {report['max_length']}",
        "",
    ]

    for name, label in CATEGORIES:
        item = report["issues"][name]
        lines.append(f"{label}: {item['count']}")
        for url in item["urls"]:
            lines.append(f"  - {url}")
        lines.append("")

    if report["has_issues"]:
        lines.append(
            f"Result: {report['issue_count']} issue(s) found "
            f"across {report['total_urls']} URL(s)."
        )
    else:
        lines.append(
            f"Result: No issues found. All {report['total_urls']} URL(s) look clean."
        )
    return "\n".join(lines)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sitemap_url_checker.py",
        description=(
            "Offline sitemap.xml and URL list checker for technical SEO. "
            "Reports duplicate, non-HTTPS, query-string, fragment, space, "
            "uppercase, overly long and trailing-slash-inconsistent URLs. "
            "No network access is used."
        ),
        epilog=(
            "Exit codes: 0 = report produced (or clean with --strict), "
            "1 = issues found with --strict, 2 = input could not be read "
            "or parsed."
        ),
    )
    parser.add_argument(
        "input",
        help="path to a sitemap.xml file or a plain-text URL list (.txt)",
    )
    parser.add_argument(
        "--format",
        choices=("auto", "xml", "txt"),
        default="auto",
        help="input format (default: auto-detect from extension/content)",
    )
    parser.add_argument(
        "--max-length",
        type=int,
        default=DEFAULT_MAX_LENGTH,
        metavar="N",
        help=f"flag URLs longer than N characters (default: {DEFAULT_MAX_LENGTH})",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="output the report as JSON instead of plain text",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="exit with code 1 when any issue is found (for CI pipelines); "
        "without this flag the tool always exits 0 after reporting",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    path = Path(args.input)

    try:
        urls = extract_urls(path, args.format)
    except FileNotFoundError:
        print(f"Error: file not found: {path}", file=sys.stderr)
        return 2
    except (OSError, ValueError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2

    report = check_urls(urls, max_length=args.max_length)
    report = {"source": str(path), **report}

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(format_text_report(report, str(path)))

    if args.strict and report["has_issues"]:
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
