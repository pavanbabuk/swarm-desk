import unittest

from bots.researcher import parse_arxiv_feed, ResearcherBot


FEED = """<?xml version="1.0"?>
<feed xmlns="http://www.w3.org/2005/Atom">
  <entry>
    <id>https://arxiv.org/abs/1234.5678</id>
    <title>  Conservation &amp; Learning\n Systems </title>
    <summary>A  useful abstract\nwith extra whitespace.</summary>
    <published>2025-01-02T03:04:05Z</published>
  </entry>
  <entry>
    <id>https://arxiv.org/abs/9999.0001</id>
    <title>Second paper</title>
    <summary>Second abstract</summary>
    <published>2025-01-03T03:04:05Z</published>
  </entry>
</feed>
"""


class ArxivParserTests(unittest.TestCase):
    def test_parses_atom_namespace_and_normalizes_text(self):
        papers = parse_arxiv_feed(FEED)

        self.assertEqual(2, len(papers))
        self.assertEqual("Conservation & Learning Systems", papers[0]["title"])
        self.assertEqual("A useful abstract with extra whitespace.", papers[0]["abstract"])
        self.assertEqual("https://arxiv.org/abs/1234.5678", papers[0]["id"])

    def test_respects_result_limit(self):
        self.assertEqual(1, len(parse_arxiv_feed(FEED, limit=1)))
        self.assertEqual([], parse_arxiv_feed(FEED, limit=0))


class ResearcherDeduplicationTests(unittest.TestCase):
    def test_does_not_add_a_finding_twice(self):
        bot = object.__new__(ResearcherBot)
        bot.findings = []
        bot.researched = set()
        finding = {"source": "arxiv", "paper": {"id": "paper-1"}}

        self.assertTrue(bot._add_finding(finding, "paper-1"))
        self.assertFalse(bot._add_finding(finding, "paper-1"))
        self.assertEqual([finding], bot.findings)

    def test_rebuilds_keys_from_mixed_findings(self):
        findings = [
            {"source": "arxiv", "paper": {"id": "paper-1"}},
            {"source": "github", "repo": "owner/repo"},
            {"source": "other", "id": "ignored"},
        ]

        self.assertEqual({"paper-1", "owner/repo"}, ResearcherBot._finding_keys(findings))


if __name__ == "__main__":
    unittest.main()
