import unittest

from agents_watch.config import DEFAULT_WORKER_TIMEOUT_SECONDS, worker_timeout_seconds


class TimeoutEnvTest(unittest.TestCase):
    def test_valid_value(self):
        self.assertEqual(worker_timeout_seconds({"FACTORY_WORKER_TIMEOUT": " 900 "}), 900)

    def test_invalid_values_fall_back_to_default(self):
        for raw in ("", "0", "-5", "abc", "1.5", "9" * 40, "١٢٣"):
            env = {"FACTORY_WORKER_TIMEOUT": raw}
            self.assertEqual(worker_timeout_seconds(env), DEFAULT_WORKER_TIMEOUT_SECONDS, raw)

    def test_missing_variable(self):
        self.assertEqual(worker_timeout_seconds({}), 2700)
