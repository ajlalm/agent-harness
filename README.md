# Laptop Detective

A small AI agent that finds out why your Windows laptop is slow, by checking one clue at a time. It runs on a harness
written from scratch in plain Python, to learn how agents work. It uses Google's Gemini models and no agent framework.

```
you> Why is my laptop slow?
  tool> check_memory {}
  clue> {"total_gb": 8.0, "used_gb": 7.7, "free_gb": 0.3, "used_percent": 95.8}
  tool> list_top_programs {"sort_by": "ram"}
  clue> {"sorted_by": "ram", "programs": [{"name": "brave.exe", "copies": 41, "ram_mb": 5494, ...

ai> Likely cause: High memory (RAM) usage ...
```

(Shortened, with a made-up RAM value.) This is a learning project in progress, not a finished product.

## Setup

You need Windows, Python 3.9 or newer (tested with 3.10 on Windows 11) and a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

1. Clone this repository.
2. Run `python -m pip install -r requirements.txt`. It installs one package, `psutil`.
3. Copy `.env.example` to `.env` and put your key in it.
4. Run `python harness.py`, and ask while the laptop feels slow.

To type `harness` anywhere, add the repository folder to your PATH.

## What the agent can do

| Tool | What it does |
|------|--------------|
| `check_memory` | Total, used and free RAM |
| `check_cpu` | CPU usage over 3 seconds |
| `check_disk` | Used and free space per drive |
| `list_top_programs` | Top 10 programs by RAM or CPU |
| `find_large_folders` | Biggest folders inside a path. Stops after 30 seconds |
| `check_uptime` | Time since the last restart |
| `manage_files` | Lists, reads, creates, updates and deletes text files, only in `playground/` |

It uses one tool per step and at most 10 steps. The answer gives a likely cause, the evidence, what you can do, and how
sure it is. Each report is saved in `playground/reports/`.

## Safety rules

These are enforced in code, not only in the prompt:

- The six checks only read. No tool can stop a program or change a setting.
- Files can change only inside `playground/`. Paths with `..` and links that lead outside are refused.
- Every create, update and delete is shown to you first, and only happens if you answer `y`.
- Updated and deleted files are first copied to `backups/`.
- Every message must start with a tool call. If no tool fits, the harness refuses, not the model.

## Good to know

- **Results are sent to Google.** This includes the names of your running programs and folders, and any file it reads.
  On the free tier, Google uses that content to improve its products.
- **It sees only this moment.** If the laptop is not slow right now, expect a "weak evidence" answer.
- **The free tier allows few requests per minute.** If you see HTTP 429, wait a minute.
- **The model can be wrong.** Check its advice before you follow it.

## Tests

```
python -m unittest -b
```

They need no API key or network.

## Learn more

- [PLAN.md](PLAN.md): the learning plan, stage by stage, with exercises
- [FLOW.md](FLOW.md): how the code runs, with one full example
- [AGENT.md](AGENT.md): each design decision, with its reasons and trade-offs
