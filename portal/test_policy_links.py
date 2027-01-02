"""Negative and positive tests for the publication policy-link gate."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from policy_links import ORIGIN, POLICY_URL, check, policy_link


class PolicyLinksTest(unittest.TestCase):
    def test_links_resolve_from_directory_and_file_routes(self):
        self.assertTrue(policy_link('<a href="../../copyright.html">Policy</a>', "course/chapter/index.html"))
        self.assertTrue(policy_link('<a href="../copyright.html">Policy</a>', "course/one.html"))
        self.assertTrue(policy_link(f'<noscript><a href="{POLICY_URL}">Policy</a></noscript>', "index.html"))
        self.assertTrue(policy_link('<base href="../"><a href="copyright.html">Policy</a>', "course/index.html"))

    def test_reject_unrelated_anchors_and_text(self):
        for html in ('<a href="copyright.html">Policy</a>',
                     '<a href="https://example.org/copyright.html">Policy</a>',
                     '<!-- <a href="../copyright.html">Policy</a> -->',
                     '&lt;a href="../copyright.html"&gt;',
                     '<a hidden href="../copyright.html">Policy</a>'):
            self.assertFalse(policy_link(html, "course/one.html"), html)

    def test_missing_or_mislinked_page_fails(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            baseline = {"course/one.html", "course/two.html"}
            (root / "course").mkdir()
            (root / "course/one.html").write_text('<a href="copyright.html">Wrong</a>')
            result = check(root, baseline)
            self.assertFalse(result["pass"])
            self.assertIn("Missing or empty root policy: copyright.html", result["errors"])
            self.assertIn("Missing direct policy link: course/one.html", result["errors"])
            self.assertIn("Missing reading page: course/two.html", result["errors"])

    def test_new_nested_reading_page_detected(self):
        from policy_links import discovered
        with TemporaryDirectory() as temp:
            root = Path(temp)
            page = root / "kafka/new-chapter/index.html"
            page.parent.mkdir(parents=True)
            page.write_text("New page")
            self.assertIn("kafka/new-chapter/index.html", discovered(root))
