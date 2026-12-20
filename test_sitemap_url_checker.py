"""Unit tests for sitemap_url_checker.py.

Run with:  python3 -m unittest test_sitemap_url_checker -v
"""

import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

import sitemap_url_checker as checker

URLSET = """<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <url><loc>https://example.com/</loc></url>
  <url><loc>https://example.com/about/</loc></url>
</urlset>
"""

SITEMAPINDEX = """<?xml version="1.0" encoding="UTF-8"?>
<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
  <sitemap><loc>https://example.com/sitemap-pages.xml</loc></sitemap>
  <sitemap><loc>https://example.com/sitemap-posts.xml</loc></sitemap>
</sitemapindex>
"""


def issue_urls(report, category):
    return report["issues"][category]["urls"]


class ParseTests(unittest.TestCase):
    def test_parse_urlset_with_namespace(self):
        self.assertEqual(
            checker.parse_sitemap_xml(URLSET),
            ["https://example.com/", "https://example.com/about/"],
        )

    def test_parse_sitemapindex(self):
        self.assertEqual(
            checker.parse_sitemap_xml(SITEMAPINDEX),
            [
                "https://example.com/sitemap-pages.xml",
                "https://example.com/sitemap-posts.xml",
            ],
        )

    def test_parse_urlset_without_namespace(self):
        xml = "<urlset><url><loc>https://example.com/a/</loc></url></urlset>"
        self.assertEqual(checker.parse_sitemap_xml(xml), ["https://example.com/a/"])

    def test_parse_rejects_malformed_xml(self):
        with self.assertRaises(ValueError):
            checker.parse_sitemap_xml("<urlset><url>")

    def test_parse_rejects_wrong_root_element(self):
        with self.assertRaises(ValueError):
            checker.parse_sitemap_xml("<feed></feed>")

    def test_parse_url_list_skips_blanks_and_comments(self):
        text = "# comment\nhttps://example.com/\n\n  https://example.com/a/  \n"
        self.assertEqual(
            checker.parse_url_list(text),
            ["https://example.com/", "https://example.com/a/"],
        )


class CheckTests(unittest.TestCase):
    def test_clean_urls_have_no_issues(self):
        report = checker.check_urls(
            ["https://example.com/", "https://example.com/about/"]
        )
        self.assertFalse(report["has_issues"])
        self.assertEqual(report["issue_count"], 0)
        self.assertEqual(report["total_urls"], 2)
        self.assertEqual(report["unique_urls"], 2)

    def test_duplicates_reported_once(self):
        report = checker.check_urls(
            [
                "https://example.com/a/",
                "https://example.com/b/",
                "https://example.com/a/",
                "https://example.com/a/",
            ]
        )
        self.assertEqual(issue_urls(report, "duplicate_urls"), ["https://example.com/a/"])
        self.assertEqual(report["total_urls"], 4)
        self.assertEqual(report["unique_urls"], 2)

    def test_non_https_query_fragment_space_uppercase(self):
        report = checker.check_urls(
            [
                "http://example.com/old/",
                "https://example.com/search/?q=seo",
                "https://example.com/about/#team",
                "https://example.com/my page/",
                "https://example.com/Blog/Post/",
            ]
        )
        self.assertEqual(issue_urls(report, "non_https_urls"), ["http://example.com/old/"])
        self.assertEqual(
            issue_urls(report, "query_string_urls"),
            ["https://example.com/search/?q=seo"],
        )
        self.assertEqual(
            issue_urls(report, "fragment_urls"), ["https://example.com/about/#team"]
        )
        self.assertEqual(issue_urls(report, "space_urls"), ["https://example.com/my page/"])
        self.assertEqual(
            issue_urls(report, "uppercase_urls"), ["https://example.com/Blog/Post/"]
        )

    def test_long_url_uses_max_length(self):
        url = "https://example.com/" + "a" * 90 + "/"
        self.assertEqual(issue_urls(checker.check_urls([url]), "long_urls"), [url])
        self.assertEqual(
            issue_urls(checker.check_urls([url], max_length=200), "long_urls"), []
        )

    def test_invalid_url_missing_scheme_or_host(self):
        report = checker.check_urls(["/relative/path/", "example.com/no-scheme"])
        self.assertEqual(len(issue_urls(report, "invalid_urls")), 2)
        # Invalid URLs are not double-counted as non-HTTPS.
        self.assertEqual(issue_urls(report, "non_https_urls"), [])

    def test_trailing_slash_minority_flagged(self):
        report = checker.check_urls(
            [
                "https://example.com/",
                "https://example.com/about/",
                "https://example.com/services/",
                "https://example.com/contact",
            ]
        )
        self.assertEqual(
            issue_urls(report, "trailing_slash_urls"), ["https://example.com/contact"]
        )

    def test_trailing_slash_consistent_pattern_not_flagged(self):
        no_slash = checker.check_urls(
            ["https://example.com/about", "https://example.com/contact"]
        )
        self.assertEqual(issue_urls(no_slash, "trailing_slash_urls"), [])
        # File-like URLs and the root never count towards the pattern.
        with_file = checker.check_urls(
            ["https://example.com/about/", "https://example.com/logo.png"]
        )
        self.assertEqual(issue_urls(with_file, "trailing_slash_urls"), [])


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        stdout, stderr = io.StringIO(), io.StringIO()
        with redirect_stdout(stdout), redirect_stderr(stderr):
            code = checker.main(argv)
        return code, stdout.getvalue(), stderr.getvalue()

    def write_temp(self, name, content):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = Path(tmp.name) / name
        path.write_text(content, encoding="utf-8")
        return str(path)

    def test_default_mode_reports_but_exits_zero(self):
        path = self.write_temp("urls.txt", "http://example.com/old/\n")
        code, out, _ = self.run_cli([path])
        self.assertEqual(code, 0)
        self.assertIn("Non-HTTPS URLs: 1", out)
        self.assertIn("issue(s) found", out)

    def test_strict_mode_exits_one_when_issues_found(self):
        path = self.write_temp("urls.txt", "http://example.com/old/\n")
        code, _, _ = self.run_cli(["--strict", path])
        self.assertEqual(code, 1)

    def test_strict_mode_exits_zero_when_clean(self):
        path = self.write_temp("sitemap.xml", URLSET)
        code, out, _ = self.run_cli(["--strict", path])
        self.assertEqual(code, 0)
        self.assertIn("No issues found", out)

    def test_json_output(self):
        path = self.write_temp("urls.txt", "https://example.com/a/\nhttps://example.com/a/\n")
        code, out, _ = self.run_cli(["--json", path])
        self.assertEqual(code, 0)
        data = json.loads(out)
        self.assertEqual(data["total_urls"], 2)
        self.assertEqual(data["issues"]["duplicate_urls"]["count"], 1)
        self.assertTrue(data["has_issues"])

    def test_missing_file_exits_two(self):
        code, _, err = self.run_cli(["/no/such/sitemap.xml"])
        self.assertEqual(code, 2)
        self.assertIn("file not found", err)


if __name__ == "__main__":
    unittest.main()
