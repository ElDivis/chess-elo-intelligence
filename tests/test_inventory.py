import unittest
from scripts.archive_inventory import inventory, TARGETS

class TestInventory(unittest.TestCase):
    def test_targets(self):
        self.assertEqual(len(TARGETS), 56)
        self.assertEqual(TARGETS[0], "1971-07")
        self.assertEqual(TARGETS[-1], "2026-01")
    def test_discovery(self):
        url = "https://github.com/ianrastall/fide-db-archive/releases/download/standard-sqlite-2026-10/fide-standard-2026-01.sqlite.zip"
        rows = inventory(f'<a href="{url}">SQLite ZIP</a><a href="{url}">duplicate</a>')
        self.assertEqual(rows[-1]["status"], "discovered_unverified")
        self.assertEqual(rows[0]["status"], "missing")
        self.assertEqual(rows[-1]["candidate_urls"], [url])
    def test_untrusted(self):
        rows = inventory('<a href="https://example.com/fide-standard-2026-01.sqlite.zip">bad</a>')
        self.assertEqual(rows[-1]["status"], "missing")
