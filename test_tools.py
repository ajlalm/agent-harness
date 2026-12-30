"""Checks the guard rails of the tools in a temporary folder. Run: python -m unittest -b"""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import harness
import tools
from agents import JOBS, SPECIALISTS


class ToolsTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.playground, self.backups = root / "playground", root / "backups"
        self.playground.mkdir()
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(self.playground)  # so the tests can use short paths too
        for target, value in (("tools.PLAYGROUND", self.playground), ("tools.BACKUPS", self.backups),
                              ("builtins.input", lambda question: "y")):
            patcher = patch(target, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def test_only_the_known_tools_exist(self):
        # If this fails you are adding a power. Check that it only reads, or stays in playground and asks first.
        agents = {"orchestrator": harness.ORCHESTRATOR, **SPECIALISTS}
        self.assertEqual({name: {f.__name__ for f in agent.tools} for name, agent in agents.items()}, {
            "orchestrator": {"out_of_scope", "ask_agent", "manage_files"},
            "memory": {"check_memory", "list_top_programs"},
            "cpu": {"check_cpu", "list_top_programs"},
            "storage": {"check_disk", "find_large_folders"},
            "gpu": {"check_gpu"},
            "system": {"check_uptime"},
        })
        self.assertEqual(set(JOBS), set(SPECIALISTS))

    def test_an_agent_cannot_use_another_agents_tool(self):
        write = {"name": "manage_files", "args": {"action": "create", "path": "a.txt", "content": "x"}}
        for agent, call in ((SPECIALISTS["memory"], write), (SPECIALISTS["memory"], {"name": "check_cpu"}),
                            (harness.ORCHESTRATOR, {"name": "check_memory"})):
            result = tools.run_tool(call, agent)
            self.assertIn("has no tool named", result["functionResponse"]["response"]["error"])
        self.assertEqual(os.listdir(), [])

    def test_optional_parameters_are_not_required(self):
        required = {d["name"]: d["parameters"]["required"] for agent in (harness.ORCHESTRATOR, *SPECIALISTS.values())
                    for d in tools.declare(agent.tools) if "parameters" in d}
        self.assertEqual(required, {"list_top_programs": ["sort_by"], "find_large_folders": ["path"],
                                    "ask_agent": ["agent", "question"], "manage_files": ["action", "path"]})

    def test_manage_files_does_all_five_actions(self):
        tools.manage_files("create", "sub/a.txt", content="one two")
        self.assertEqual(tools.manage_files("list", "."), ["sub/"])
        tools.manage_files("update", "sub/a.txt", old_text="two", new_text="three")
        self.assertEqual(tools.manage_files("read", "sub/a.txt"), "one three")
        tools.manage_files("delete", "sub/a.txt")
        self.assertEqual(tools.manage_files("list", "sub"), [])
        with self.assertRaises(ValueError):
            tools.manage_files("move", "sub")

    def test_manage_files_blocks_outside_paths(self):
        outside = self.playground.parent / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("keep me")
        paths = ["../outside/secret.txt", "sub/../../outside/secret.txt", str(outside / "secret.txt")]
        if os.name == "nt":
            import _winapi
            _winapi.CreateJunction(str(outside), str(self.playground / "link"))  # a folder link, needs no admin
            paths.append("link/secret.txt")
        try:
            os.symlink(outside / "secret.txt", self.playground / "symlink.txt")
            paths.append("symlink.txt")
        except OSError:
            print("symlink not tested: Windows needs admin or developer mode to create one")
        for path in paths:
            for action in ("list", "read", "create", "update", "delete"):
                with self.subTest(path=path, action=action), self.assertRaisesRegex(ValueError, "playground"):
                    tools.manage_files(action, path, content="x", old_text="keep", new_text="x")
        self.assertEqual((os.listdir(outside), (outside / "secret.txt").read_text()), (["secret.txt"], "keep me"))

    def test_delete_asks_first_and_keeps_a_copy(self):
        Path("a.txt").write_text("old")
        with patch("builtins.input", return_value="n"), self.assertRaisesRegex(ValueError, "said no"):
            tools.manage_files("delete", "a.txt")
        self.assertTrue(Path("a.txt").exists())
        tools.manage_files("delete", "a.txt")
        self.assertFalse(Path("a.txt").exists())
        self.assertEqual([f.read_text() for f in self.backups.glob("*a.txt")], ["old"])
        Path("folder").mkdir()
        for path in ("folder", ".", "missing.txt"):
            with self.subTest(path), self.assertRaises(ValueError):
                tools.manage_files("delete", path)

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
        self.assertEqual(source, str(self.playground / "a.txt"))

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
        with self.assertRaises(OSError):
            tools.delete_file("a.txt")
        self.assertEqual(Path("a.txt").read_text(), "old")

    def test_wrong_values_from_the_model_do_not_crash(self):
        create = {"action": "create"}
        for args in (None, {}, [1], {**create, "path": 5}, {**create, "path": "a.json", "content": {"a": 1}}, {"x": 1}):
            with self.subTest(args):
                result = tools.run_tool({"name": "manage_files", "args": args}, harness.ORCHESTRATOR)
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
        forbidden = ["../x", "sub/../../x", str(self.playground / "x"), "/x", "//server/share/x", "a.txt:hidden",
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

    def test_a_failing_check_does_not_crash(self):
        with patch("psutil.virtual_memory", side_effect=RuntimeError("no counter")):
            result = tools.run_tool({"name": "check_memory"}, SPECIALISTS["memory"])
        self.assertEqual(result["functionResponse"]["response"], {"error": "no counter"})


if __name__ == "__main__":
    unittest.main()
