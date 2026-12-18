import os
import tempfile
import unittest

from agents_watch.statefs import (
    flag_is_set,
    read_json_file,
    recorder_lock,
    set_flag,
    write_json_atomic,
)


class StateFsTest(unittest.TestCase):
    def test_second_process_cannot_take_the_lock(self):
        with tempfile.TemporaryDirectory() as state:
            with recorder_lock(state) as first:
                self.assertTrue(first)
                self.assertFalse(os.stat(state).st_mode & 0o077)
                with recorder_lock(state) as second:
                    self.assertFalse(second)
            with recorder_lock(state) as again:
                self.assertTrue(again)

    def test_atomic_write_creates_private_dir_and_leaves_no_temp(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "new", "a.json")
            write_json_atomic(path, {"a": 1})
            self.assertEqual(read_json_file(path), {"a": 1})
            self.assertEqual(os.listdir(os.path.dirname(path)), ["a.json"])
            self.assertEqual(oct(os.stat(os.path.dirname(path)).st_mode & 0o777), "0o700")
            self.assertIsNone(read_json_file(os.path.join(root, "missing.json")))

    def test_flag_toggle(self):
        with tempfile.TemporaryDirectory() as root:
            state = os.path.join(root, "s")
            self.assertFalse(flag_is_set(state, "alerts-off"))
            set_flag(state, "alerts-off", True)
            self.assertTrue(flag_is_set(state, "alerts-off"))
            set_flag(state, "alerts-off", False)
            set_flag(state, "alerts-off", False)
            self.assertFalse(flag_is_set(state, "alerts-off"))
