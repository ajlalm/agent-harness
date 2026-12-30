"""Read-only checks for the Laptop Detective. Nothing here stops programs, changes settings or writes files."""
import json
import os
import re
import stat
import subprocess
import time
from datetime import datetime
from pathlib import Path

import psutil

MB, GB = 1024**2, 1024**3
CPU_SECONDS = 3
SCAN_SECONDS = 30
TOP = 10
GPU_SECONDS = 60
# Fixed text, never built from anything the model says. It only asks Windows for numbers.
GPU_SCRIPT = """$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
@{
  cards = @(Get-CimInstance Win32_VideoController | ForEach-Object { $_.Name })
  engines = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUEngine |
    Where-Object { $_.UtilizationPercentage -gt 0 } | Select-Object Name, UtilizationPercentage)
  memory = @(Get-CimInstance Win32_PerfFormattedData_GPUPerformanceCounters_GPUAdapterMemory |
    Select-Object DedicatedUsage, SharedUsage)
} | ConvertTo-Json -Depth 3 -Compress"""


def check_memory():
    """Show total, used and free RAM."""
    memory = psutil.virtual_memory()
    return {
        "total_gb": round(memory.total / GB, 1),
        "used_gb": round((memory.total - memory.available) / GB, 1),
        "free_gb": round(memory.available / GB, 1),
        "used_percent": memory.percent,
    }


def check_cpu():
    """Measure CPU usage for a few seconds. One core near 100% while the average is low means one busy program."""
    cores = psutil.cpu_percent(interval=CPU_SECONDS, percpu=True)
    return {
        "measured_seconds": CPU_SECONDS,
        "average_percent": round(sum(cores) / len(cores), 1),
        "busiest_core_percent": max(cores),
        "cores": len(cores),
    }


def check_disk():
    """Show used and free space for each drive."""
    drives = []
    for drive in psutil.disk_partitions():
        try:
            usage = psutil.disk_usage(drive.mountpoint)
        except OSError as error:  # for example an empty DVD drive or a locked disk
            drives.append({"drive": drive.mountpoint, "error": str(error)})
            continue
        drives.append({
            "drive": drive.mountpoint,
            "total_gb": round(usage.total / GB, 1),
            "used_gb": round(usage.used / GB, 1),
            "free_gb": round(usage.free / GB, 1),
            "used_percent": usage.percent,
        })
    return drives


def list_top_programs(sort_by):
    """List the 10 programs that use the most RAM or CPU. Copies of the same program are added together."""
    if sort_by not in ("ram", "cpu"):
        raise ValueError('sort_by must be "ram" or "cpu".')
    processes = [process for process in psutil.process_iter() if process.pid != 0]  # 0 is Windows doing nothing
    for process in processes:
        try:
            process.cpu_percent()  # starts the measurement, the call after the sleep reads it
        except psutil.Error:
            pass
    time.sleep(CPU_SECONDS)

    programs, unreadable = {}, 0
    for process in processes:
        try:
            name, ram, cpu = process.name(), process.memory_info().rss, process.cpu_percent()
        except psutil.Error:  # it closed meanwhile, or Windows protects it
            unreadable += 1
            continue
        total = programs.setdefault(name, {"copies": 0, "ram": 0, "cpu": 0})
        total["copies"] += 1
        total["ram"] += ram
        total["cpu"] += cpu / psutil.cpu_count()  # makes 100% mean the whole CPU, not one core

    top = sorted(programs.items(), key=lambda item: item[1][sort_by], reverse=True)[:TOP]
    return {
        "sorted_by": sort_by,
        "programs": [
            {"name": name, "copies": t["copies"], "ram_mb": round(t["ram"] / MB), "cpu_percent": round(t["cpu"], 1)}
            for name, t in top
        ],
        "not_readable": unreadable,
    }


def find_large_folders(path):
    """Show the 10 biggest folders directly inside a folder. Call it again on the biggest one to look deeper."""
    folder = Path(path).expanduser()
    if len(folder.drive) != 2 or not folder.is_absolute():  # also stops //server/share, another computer
        raise ValueError(r"Use a full path on this laptop, such as C:\ or C:\Users.")
    if not folder.is_dir():
        raise ValueError(f"Not a folder: {folder}")

    sizes, waiting, own_files, unreadable = {}, {"": [folder]}, 0, 0
    deadline = time.monotonic() + SCAN_SECONDS
    # Take turns, one subfolder each, so every folder gets a fair count if time runs out.
    while waiting and time.monotonic() < deadline:
        for name in list(waiting):
            try:
                entries = list(os.scandir(waiting[name].pop()))
            except OSError:
                entries = []
                unreadable += 1
            for entry in entries:
                try:
                    info = entry.stat(follow_symlinks=False)
                except OSError:
                    unreadable += 1
                    continue
                if entry.is_symlink() or getattr(info, "st_reparse_tag", 0) == stat.IO_REPARSE_TAG_MOUNT_POINT:
                    continue  # a link to a folder that is counted somewhere else
                if stat.S_ISDIR(info.st_mode):
                    if name:
                        waiting[name].append(entry.path)
                    else:
                        sizes[entry.name], waiting[entry.name] = 0, [entry.path]
                elif getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_OFFLINE:
                    continue  # a cloud file, such as OneDrive, that takes no space here
                elif name:
                    sizes[name] += info.st_size
                else:
                    own_files += info.st_size
            if not waiting[name]:
                del waiting[name]

    biggest = sorted(sizes, key=sizes.get, reverse=True)[:TOP]
    result = {
        "path": str(folder),
        "folders": [{"name": name, "gb": round(sizes[name] / GB, 2)} for name in biggest],
        "files_directly_here_gb": round(own_files / GB, 2),
        "not_readable": unreadable,
    }
    if waiting:
        result["warning"] = "Time ran out. These folders are at least this big: " + ", ".join(
            name for name in biggest if name in waiting
        )
    return result


def check_uptime():
    """Show the time since the last restart. On Windows, "Shut down" often does not reset it, but "Restart" does."""
    started = psutil.boot_time()
    hours = int((time.time() - started) // 3600)
    return {
        "last_restart": f"{datetime.fromtimestamp(started):%Y-%m-%d %H:%M}",
        "uptime": f"{hours // 24} days {hours % 24} hours",
    }


def check_gpu():
    """Show how busy the graphics chip is, its memory use, and the programs that use it most."""
    powershell = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        run = subprocess.run([str(powershell), "-NoProfile", "-NonInteractive", "-Command", GPU_SCRIPT],
                             capture_output=True, encoding="utf-8", errors="replace", timeout=GPU_SECONDS)
    except subprocess.TimeoutExpired:
        raise ValueError(f"Windows did not report GPU numbers within {GPU_SECONDS} seconds.") from None
    if run.returncode != 0:
        raise ValueError(f"Windows could not report GPU numbers: {run.stderr.strip()[:200]}")
    data = json.loads(run.stdout)

    # A GPU has several engines (3D, video, copy). Programs share an engine, so add them up per engine.
    engines, programs = {}, {}
    for entry in data["engines"]:
        match = re.match(r"pid_(\d+)_(.+_eng_\d+)_", entry["Name"])
        if match:
            pid, engine, percent = int(match[1]), match[2], entry["UtilizationPercentage"]
            engines[engine] = engines.get(engine, 0) + percent
            programs[pid] = max(programs.get(pid, 0), percent)
    top = []
    for pid in sorted(programs, key=programs.get, reverse=True)[:5]:
        try:
            top.append({"name": psutil.Process(pid).name(), "gpu_percent": programs[pid]})
        except psutil.Error:  # it closed meanwhile
            pass
    return {
        "cards": data["cards"],
        "busiest_engine_percent": min(100, max(engines.values(), default=0)),
        "memory_used_gb": round(sum(m["DedicatedUsage"] + m["SharedUsage"] for m in data["memory"]) / GB, 1),
        "top_programs": top,
    }
