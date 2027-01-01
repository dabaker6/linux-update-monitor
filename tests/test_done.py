import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from umon import cli
from umon.models import Finding
from umon.storage.sqlite import SQLiteStore


class DoneCategoryTests(unittest.TestCase):
    def setUp(self):
        fd, self.path = tempfile.mkstemp(suffix=".db")
        os.close(fd)
        self.store = SQLiteStore(self.path)
        for source, key in [("apt", "a1"), ("apt", "a2"), ("docker", "d1"),
                            ("system", "s1")]:
            self.store.add_finding("Box", source, Finding(key, key, key))
        self.store.commit()

    def tearDown(self):
        self.store.close()
        os.remove(self.path)

    def pending(self):
        return sorted(r["unique_key"] for r in self.store.all_rows()
                      if r["actioned"] == 0)

    def run_cli(self, *args):
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.dispatch(self.store, ["update_monitor.py", *args])
        return code, out.getvalue(), err.getvalue()

    def test_done_all_category_only_touches_that_category(self):
        code, out, _ = self.run_cli("done-all", "apt")
        self.assertEqual(code, 0)
        self.assertIn("2 item(s) marked actioned in category 'apt'", out)
        self.assertEqual(self.pending(), ["d1", "s1"])

    def test_done_all_without_category_marks_everything(self):
        self.run_cli("done-all")
        self.assertEqual(self.pending(), [])

    def test_done_with_category_name(self):
        self.run_cli("done", "docker")
        self.assertEqual(self.pending(), ["a1", "a2", "s1"])

    def test_done_with_guid_prefix_still_works(self):
        guid = next(r["guid"] for r in self.store.all_rows()
                    if r["unique_key"] == "d1")
        self.run_cli("done", guid[:8])
        self.assertNotIn("d1", self.pending())

    def test_unknown_category_is_an_error_and_changes_nothing(self):
        code, _, err = self.run_cli("done-all", "aptt")
        self.assertEqual(code, 1)
        self.assertIn("unknown category 'aptt'", err)
        self.assertEqual(len(self.pending()), 4)


if __name__ == "__main__":
    unittest.main()
