# Sitemap URL Checker — Offline sitemap.xml Auditor for Technical SEO

A free, offline **sitemap.xml checker** and **URL list auditor** for technical
SEO. Point it at your `sitemap.xml` file (or a plain-text list of URLs) and it
instantly reports duplicate URLs, non-HTTPS URLs, query strings, fragments,
spaces, uppercase letters, overly long URLs and trailing-slash
inconsistencies — the URL hygiene problems that waste crawl budget and weaken
indexing signals.

No network access, no API key, no dependencies: one Python file using only the
standard library. Your sitemap never leaves your machine, which makes it safe
for staging sites, client audits and CI pipelines.

## What it does

Search engines use your sitemap to discover and prioritise pages. A sitemap
full of duplicates, `http://` URLs, tracking parameters, `#fragment` URLs or
mixed trailing-slash patterns sends mixed signals about which URL is
canonical. This tool reads the file locally and gives you a clear,
category-by-category report of every offending URL so you can fix the sitemap
at the source.

## Features

- **Parses real sitemaps** — both `<urlset>` and `<sitemapindex>` documents,
  with or without the standard sitemap namespace
- **Also accepts plain-text URL lists** (`.txt`, one URL per line, `#` comment
  lines allowed) — handy for exports from crawlers and spreadsheets
- **Duplicate URL detection** with total vs. unique URL counts
- **Non-HTTPS URL detection** (`http://` and any other non-HTTPS scheme)
- **Query string and fragment detection** (`?utm_source=...`, `#section`)
- **Space and uppercase detection** in URL paths
- **Overly long URL detection** (default limit 100 characters, adjustable
  with `--max-length`)
- **Trailing-slash pattern consistency check** — finds the minority pattern
  (for example one `/contact` among `/about/`, `/services/`, …) and flags
  only the URLs that break it; the root URL and file-like URLs such as
  `/logo.png` are ignored
- **Invalid URL detection** (missing scheme or host)
- **Plain-text or JSON report** (`--json`) with per-category counts and the
  offending URLs
- **CI-friendly exit codes** — report-only by default, `--strict` exits
  non-zero when issues are found
- **100% offline and dependency-free** — Python standard library only

## Installation

Requires Python 3.9 or newer. There is nothing to pip-install.

```bash
git clone https://github.com/<your-username>/sitemap-url-checker.git
cd sitemap-url-checker
python3 sitemap_url_checker.py --help
```

Or simply download `sitemap_url_checker.py` and run it directly.

## Usage

Check a sitemap file:

```bash
python3 sitemap_url_checker.py path/to/sitemap.xml
```

Check a plain-text URL list:

```bash
python3 sitemap_url_checker.py urls.txt
```

Useful options:

```bash
# Machine-readable JSON report
python3 sitemap_url_checker.py sitemap.xml --json

# Fail a CI build when any issue is found
python3 sitemap_url_checker.py sitemap.xml --strict

# Flag URLs longer than 115 characters instead of the default 100
python3 sitemap_url_checker.py sitemap.xml --max-length 115

# Force the input format instead of auto-detecting it
python3 sitemap_url_checker.py my-sitemap --format xml
```

### Exit codes

| Code | Meaning |
| ---- | ------- |
| `0` | Report produced (default mode), or no issues found with `--strict` |
| `1` | Issues found and `--strict` was given |
| `2` | Input file could not be read or parsed |

By default the tool is **report-only** and exits `0` even when it finds
issues, so it is safe to run interactively. Add `--strict` in CI or a
pre-deploy script when you want issues to fail the build.

## Example

The repository ships with [`examples/sitemap.xml`](examples/sitemap.xml), a
sample sitemap containing a few deliberate issues. Running:

```bash
python3 sitemap_url_checker.py examples/sitemap.xml
```

produces:

```text
Sitemap URL Checker Report
==========================
Source: examples/sitemap.xml
Total URLs: 13
Unique URLs: 12
Max URL length: 100

Duplicate URLs: 1
  - https://example.com/services/seo/

Non-HTTPS URLs: 1
  - http://example.com/old-page/

URLs with query strings: 1
  - https://example.com/search/?q=seo

URLs with fragments: 1
  - https://example.com/about/#team

URLs with spaces: 1
  - https://example.com/my page/

URLs with uppercase letters in the path: 1
  - https://example.com/Blog/SEO-Tips/

Overly long URLs: 1
  - https://example.com/blog/the-complete-beginners-guide-to-technical-seo-and-sitemap-optimisation-for-small-business-websites/

Trailing-slash pattern inconsistencies: 1
  - https://example.com/contact

Invalid URLs (missing scheme or host): 0

Result: 8 issue(s) found across 13 URL(s).
```

A sample text list is included too:

```bash
python3 sitemap_url_checker.py examples/urls.txt --json
```

## Running the tests

```bash
python3 -m unittest test_sitemap_url_checker -v
```

## How the checks work

- **Duplicates** are exact string matches; each duplicated URL is listed once.
- **Uppercase** is checked in the URL path only, since hostnames are
  case-insensitive but paths usually are not.
- **Spaces** means literal space or tab characters; percent-encoded `%20` is
  not flagged.
- **Trailing slash**: only page-like URLs count (not `/`, not file-like URLs
  such as `/page.html`). If both patterns appear, the minority is flagged;
  on an exact tie, URLs without a trailing slash are flagged. A sitemap that
  consistently uses either pattern reports no issue.
- The tool never fetches URLs, so it does not check HTTP status codes,
  redirects or `robots.txt` — it audits the sitemap file itself.

## License

MIT — see [LICENSE](LICENSE). Copyright (c) 2026 SMM Ahsan.
