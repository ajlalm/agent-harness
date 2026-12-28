"""Checks the guard rails of the tools in a temporary folder. Run: python -m unittest -b"""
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
        for target, value in (("tools.BACKUPS", self.backups), ("builtins.input", lambda question: "y")):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_no_delete_tool_exists(self):
        # If this fails you are adding a power. Check it cannot delete or overwrite anything, and asks first.
        self.assertEqual(set(tools.FUNCTIONS), {"out_of_scope", "list_files", "read_file", "create_file", "edit_file"})

    def test_create_read_list(self):
        tools.create_file("src/a.txt", "héllo\n")
        self.assertEqual(tools.read_file("src/a.txt"), "héllo\n")
        self.assertEqual(tools.list_files("."), ["src/"])

    def test_create_never_overwrites(self):
        tools.create_file("a.txt", "first")
        with self.assertRaises(ValueError):
            tools.create_file("a.txt", "second")
        self.assertEqual(tools.read_file("a.txt"), "first")

    def test_nothing_changes_unless_you_say_yes(self):
        Path("a.txt").write_text("old")
        for reply in ("", "n", "maybe", EOFError):
            with self.subTest(reply), patch("builtins.input", side_effect=[reply]):
                with self.assertRaisesRegex(ValueError, "said no"):
                    tools.edit_file("a.txt", "old", "new")
            with self.subTest(reply), patch("builtins.input", side_effect=[reply]):
                with self.assertRaisesRegex(ValueError, "said no"):
                    tools.create_file("sub/b.txt", "new")
        self.assertEqual((Path("a.txt").read_text(), os.listdir()), ("old", ["a.txt"]))

    def test_your_own_change_during_approval_is_kept(self):
        Path("a.txt").write_text("old")

        def change_file_then_agree(question):
            Path("a.txt").write_text("old, plus my work")
            return "y"

        with patch("builtins.input", change_file_then_agree), self.assertRaisesRegex(ValueError, "changed while"):
            tools.edit_file("a.txt", "old", "new")
        self.assertEqual(Path("a.txt").read_text(), "old, plus my work")

    def test_control_characters_cannot_fake_the_preview(self):
        self.assertEqual(tools.printable("a\x1b[2Jb\r\nc\rd"), "a?[2Jb\nc?d")

    def test_edit_saves_old_version_and_keeps_line_endings(self):
        Path("a.txt").write_bytes(b"one\r\ntwo\r\nthree\r\n")
        tools.edit_file("a.txt", "one\ntwo", "1\n2")
        self.assertEqual(Path("a.txt").read_bytes(), b"1\r\n2\r\nthree\r\n")
        name, source = (self.backups / "log.txt").read_text(encoding="utf-8").rstrip("\n").split("\t")
        self.assertEqual((self.backups / name).read_bytes(), b"one\r\ntwo\r\nthree\r\n")
        self.assertEqual(source, str(self.workspace / "a.txt"))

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

    def test_wrong_values_from_the_model_do_not_crash(self):
        for args in (None, {}, {"path": 5, "content": "x"}, {"path": "a.json", "content": {"a": 1}}, {"x": 1}):
            with self.subTest(args):
                result = tools.run_tool({"name": "create_file", "args": args})
                self.assertIn("error", result["functionResponse"]["response"])
        self.assertEqual(os.listdir(), [])

    def test_long_listings_are_cut(self):
        for number in range(4):
            Path(f"{number}.txt").touch()
        with patch("tools.MAX_NAMES", 3):
            self.assertEqual(tools.list_files("."), ["0.txt", "1.txt", "2.txt", "... and 1 more"])
        with patch("tools.MAX_NAMES", 4):
            self.assertEqual(len(tools.list_files(".")), 4)

    def test_forbidden_paths(self):
        Path(".env").write_text("KEY=secret")
        forbidden = ["../x", "sub/../../x", str(self.workspace / "x"), "/x", "//server/share/x", "a.txt:hidden",
                     ".env", ".ENV", "sub/.env.local", "prod.env", "prod.env.txt", ".git/hooks/pre-commit",
                     ".ssh/config", ".vscode/tasks.json", "keys/id_rsa", "server.PEM", "credentials.json"]
        if os.name == "nt":
            forbidden += [".env.", ".env ", "C:x", "NUL"]
        for path in forbidden:
            with self.subTest(path), self.assertRaises(ValueError):
                tools.safe_path(path)
        for path in (".", "environment.py", "src/key.py", "id_generator.py"):
            with self.subTest(path):
                tools.safe_path(path)

    def test_own_files_are_off_limits_except_playground(self):
        os.chdir(tools.HOME)
        for path in ("tools.py", "json.py", "backups/x", ".env"):
            with self.subTest(path), self.assertRaises(ValueError):
                tools.safe_path(path)
        self.assertEqual(tools.safe_path("playground/x"), tools.PLAYGROUND / "x")


if __name__ == "__main__":
    unittest.main()
