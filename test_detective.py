"""Checks the detective tools with known values, so the results can be compared. Run: python -m unittest -b"""
import json
import os
import subprocess
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import psutil

import detective


class DetectiveTest(unittest.TestCase):
    def test_check_memory(self):
        fake = SimpleNamespace(total=16 * detective.GB, available=4 * detective.GB, percent=75.0)
        with patch("psutil.virtual_memory", return_value=fake):
            result = detective.check_memory()
        self.assertEqual(result, {"total_gb": 16.0, "used_gb": 12.0, "free_gb": 4.0, "used_percent": 75.0})

    def test_check_cpu(self):
        with patch("psutil.cpu_percent", return_value=[100.0, 10.0, 10.0, 0.0]):
            result = detective.check_cpu()
        self.assertEqual((result["average_percent"], result["busiest_core_percent"], result["cores"]), (30.0, 100.0, 4))

    def test_check_disk_reports_a_bad_drive_and_goes_on(self):
        drives = [SimpleNamespace(mountpoint="D:\\"), SimpleNamespace(mountpoint="C:\\")]
        usage = SimpleNamespace(total=100 * detective.GB, used=95 * detective.GB, free=5 * detective.GB, percent=95.0)
        with patch("psutil.disk_partitions", return_value=drives), \
                patch("psutil.disk_usage", side_effect=[PermissionError("not ready"), usage]):
            result = detective.check_disk()
        self.assertEqual(result[0], {"drive": "D:\\", "error": "not ready"})
        self.assertEqual((result[1]["free_gb"], result[1]["used_percent"]), (5.0, 95.0))

    def test_list_top_programs_adds_copies_and_sorts(self):
        def process(pid, name, ram_mb, cpu):
            fake = MagicMock(pid=pid)
            fake.name.return_value = name
            fake.memory_info.return_value.rss = ram_mb * detective.MB
            fake.cpu_percent.return_value = cpu
            return fake

        protected = process(9, "secret.exe", 1, 0)
        protected.memory_info.side_effect = psutil.AccessDenied(9)
        running = [process(0, "Idle", 0, 400), process(1, "chrome.exe", 300, 4), process(2, "chrome.exe", 300, 4),
                   process(3, "game.exe", 500, 200), protected]
        running += [process(10 + i, f"small{i}.exe", 1, 0) for i in range(20)]
        with patch("psutil.process_iter", return_value=running), patch("psutil.cpu_count", return_value=4), \
                patch("time.sleep"):
            by_ram, by_cpu = detective.list_top_programs("ram"), detective.list_top_programs("cpu")
        self.assertEqual(by_ram["programs"][0], {"name": "chrome.exe", "copies": 2, "ram_mb": 600, "cpu_percent": 2.0})
        self.assertEqual(by_cpu["programs"][0], {"name": "game.exe", "copies": 1, "ram_mb": 500, "cpu_percent": 50.0})
        self.assertEqual((len(by_ram["programs"]), by_ram["not_readable"]), (10, 1))
        with self.assertRaises(ValueError):
            detective.list_top_programs("size")

    def test_find_large_folders(self):
        with tempfile.TemporaryDirectory() as temporary, patch("detective.GB", 1):
            root = Path(temporary).resolve()
            for name, size in (("outside/huge.bin", 9000), ("here/small/a", 10), ("here/big/deep/er/b", 500),
                               ("here/big/c", 5), ("here/own", 7)):
                (root / name).parent.mkdir(parents=True, exist_ok=True)
                (root / name).write_bytes(b"x" * size)
            if os.name == "nt":  # a link must not be followed
                import _winapi
                _winapi.CreateJunction(str(root / "outside"), str(root / "here/small/link"))
            result = detective.find_large_folders(str(root / "here"))
            self.assertEqual(result["folders"], [{"name": "big", "gb": 505}, {"name": "small", "gb": 10}])
            self.assertEqual((result["files_directly_here_gb"], "warning" in result), (7, False))
            with patch("detective.SCAN_SECONDS", 0):
                self.assertIn("warning", detective.find_large_folders(str(root / "here")))
            for bad in (str(root / "missing"), str(root / "here/own"), "here", "C:", "//server/share", ""):
                with self.subTest(bad), self.assertRaises(ValueError):
                    detective.find_large_folders(bad)

    def test_check_gpu_adds_programs_per_engine(self):
        def engine(pid, number, percent):
            return {"Name": f"pid_{pid}_luid_0x0_0x1_phys_0_eng_{number}_engtype_3D", "UtilizationPercentage": percent}

        data = {"cards": ["Test GPU"], "memory": [{"DedicatedUsage": detective.GB, "SharedUsage": detective.GB}],
                "engines": [engine(1, 0, 50), engine(2, 0, 40), engine(1, 3, 20)]}
        done = SimpleNamespace(returncode=0, stdout=json.dumps(data), stderr="")
        names = {1: "game.exe", 2: "video.exe"}
        with patch("subprocess.run", return_value=done), \
                patch("psutil.Process", side_effect=lambda pid: SimpleNamespace(name=lambda: names[pid])):
            result = detective.check_gpu()
        self.assertEqual((result["busiest_engine_percent"], result["memory_used_gb"]), (90, 2.0))
        self.assertEqual(result["top_programs"], [{"name": "game.exe", "gpu_percent": 50},
                                                  {"name": "video.exe", "gpu_percent": 40}])

    def test_check_gpu_reports_failure(self):
        failed = SimpleNamespace(returncode=1, stdout="", stderr="Invalid class")
        for outcome, words in (([failed], "Invalid class"), (subprocess.TimeoutExpired("x", 60), "within 60 seconds")):
            with patch("subprocess.run", side_effect=outcome), self.assertRaisesRegex(ValueError, words):
                detective.check_gpu()

    def test_check_uptime(self):
        with patch("psutil.boot_time", return_value=time.time() - (9 * 24 + 5) * 3600 - 60):
            self.assertEqual(detective.check_uptime()["uptime"], "9 days 5 hours")


if __name__ == "__main__":
    unittest.main()
