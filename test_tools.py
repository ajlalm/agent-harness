"""Checks the safety rules of the tools in a temporary folder. Run: python -m unittest -v"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import tools


class ToolsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.workspace, self.backups = root / "work", root / "backups"
        self.workspace.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.workspace)
        patcher = patch("tools.BACKUPS", self.backups)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_no_delete_tool_exists(self):
        # If this fails you are adding a power. Check it cannot delete or overwrite anything.
        self.assertEqual(set(tools.FUNCTIONS), {"list_files", "read_file", "create_file", "edit_file"})

    def test_create_read_list(self):
        tools.create_file("src/a.txt", "héllo\n")
        self.assertEqual(tools.read_file("src/a.txt"), "héllo\n")
        self.assertEqual(tools.list_files("."), ["src/"])

    def test_create_never_overwrites(self):
        tools.create_file("a.txt", "first")
        with self.assertRaises(FileExistsError):
            tools.create_file("a.txt", "second")
        self.assertEqual(tools.read_file("a.txt"), "first")

    def test_edit_saves_old_version_and_keeps_line_endings(self):
        Path("a.txt").write_bytes(b"one\r\ntwo\r\nthree\r\n")
        tools.edit_file("a.txt", "one\ntwo", "1\n2")
        self.assertEqual(Path("a.txt").read_bytes(), b"1\r\n2\r\nthree\r\n")
        self.assertEqual([file.read_bytes() for file in self.backups.iterdir()], [b"one\r\ntwo\r\nthree\r\n"])

    def test_bad_edits_change_nothing(self):
        Path("a.txt").write_text("x x")
        for old, new in (("missing", "y"), ("x", "y"), ("x x", " \n")):
            with self.assertRaises(ValueError):
                tools.edit_file("a.txt", old, new)
        self.assertEqual(Path("a.txt").read_text(), "x x")

    def test_no_edit_without_a_backup(self):
        Path("a.txt").write_text("old")
        self.backups.write_text("a file is in the way")
        with self.assertRaises(OSError):
            tools.edit_file("a.txt", "old", "new")
        self.assertEqual(Path("a.txt").read_text(), "old")

    def test_forbidden_paths(self):
        Path(".env").write_text("KEY=secret")
        forbidden = ["../x", "sub/../../x", str(self.workspace / "x"), "/x", "//server/share/x", "a.txt:hidden",
                     ".env", ".ENV", "sub/.env.local", ".git/hooks/pre-commit"]
        if os.name == "nt":
            forbidden += [".env.", ".env ", "C:x", "NUL"]
        for path in forbidden:
            with self.subTest(path), self.assertRaises(ValueError):
                tools.safe_path(path)

    def test_own_files_are_off_limits_except_playground(self):
        os.chdir(tools.HOME)
        for path in ("tools.py", "json.py", "backups/x", ".env"):
            with self.subTest(path), self.assertRaises(ValueError):
                tools.safe_path(path)
        self.assertEqual(tools.safe_path("playground/x"), tools.PLAYGROUND / "x")


if __name__ == "__main__":
    unittest.main()
