import os
import tempfile
import unittest
from datetime import datetime

from agents_watch.quota import describe_quota, parse_quota_until, read_quotas
from tests.samples import NOW


class QuotaParsingTest(unittest.TestCase):
    def test_valid_future_value(self):
        self.assertEqual(parse_quota_until(f"{int(NOW) + 600}\n", NOW), int(NOW) + 600)

    def test_junk_past_and_absurd_values_are_ignored(self):
        for text in (
            "",
            "abc",
            "12x",
            "-5",
            "1.5e9",
            "\x00",
            f"{int(NOW) - 1}",
            str(int(NOW)),
            "9" * 12,
        ):
            self.assertIsNone(parse_quota_until(text, NOW), text)

    def test_only_worker_files_are_read(self):
        with tempfile.TemporaryDirectory() as folder:
            files = {
                "codex": f"{int(NOW) + 100}",
                "cursor": "junk",
                "cursor-models.txt": f"{int(NOW) + 100}",
            }
            for name, content in files.items():
                with open(os.path.join(folder, name), "w") as handle:
                    handle.write(content)
            self.assertEqual(read_quotas(folder, NOW), {"codex": int(NOW) + 100})
        self.assertEqual(read_quotas("/nonexistent-dir-for-test", NOW), {})

    def test_description_adds_date_only_when_not_today(self):
        now = datetime(2026, 12, 18, 9, 0).timestamp()
        today = datetime(2026, 12, 18, 14, 0).timestamp()
        later = datetime(2026, 12, 20, 14, 0).timestamp()
        self.assertEqual(describe_quota("codex", today, now), "codex: no quota until 14:00")
        self.assertEqual(describe_quota("codex", later, now), "codex: no quota until Dec 20 14:00")
