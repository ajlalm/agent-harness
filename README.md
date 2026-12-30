# Laptop Detective

A small team of AI agents that finds out why your Windows laptop is slow. An **orchestrator** asks five
**specialists** (memory, CPU, storage, GPU and system), one at a time, and then gives you an answer. It runs on a harness
written from scratch in plain Python, to learn how agents work. It uses Google's Gemini models and no agent framework.

```
you> Why is my laptop slow?
  orchestrator> ask_agent {"agent": "memory", "question": "How full is the RAM and which programs are using it?"}
  memory> check_memory {}
  clue> {"total_gb": 8.0, "used_gb": 7.7, "free_gb": 0.3, "used_percent": 95.8}
  memory> list_top_programs {"sort_by": "ram"}
  memory says> Yes, there is a problem with RAM usage, which is at 95.8% ...
  orchestrator> ask_agent {"agent": "cpu", ...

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

## The team

| Agent | What it does | Its tools |
|-------|--------------|-----------|
| orchestrator | Talks to you, decides who to ask, gives the answer | `ask_agent`, `manage_files` |
| memory | How full the RAM is, and who uses it | `check_memory`, `list_top_programs` |
| cpu | How busy the processor is, and why | `check_cpu`, `list_top_programs` |
| storage | How full the drives are, and which folders are big | `check_disk`, `find_large_folders` |
| gpu | How busy the graphics chip is, and who uses it | `check_gpu` |
| system | Time since the last restart | `check_uptime` |

The orchestrator has at most 10 steps, and each specialist at most 4. The answer gives a likely cause, the evidence, what
you can do, and how sure it is. Each report is saved in `playground/reports/`. The orchestrator can also list, read,
create, update and delete text files, only in `playground/`.

## Safety rules

These are enforced in code, not only in the prompt:

- The seven checks only read. No tool can stop a program or change a setting.
- Each agent can use only its own tools. The specialists cannot touch files.
- Files can change only inside `playground/`. Paths with `..` and links that lead outside are refused.
- Every create, update and delete is shown to you first, and only happens if you answer `y`.
- Updated and deleted files are first copied to `backups/`.
- Every message must start with a tool call. If no tool fits, the harness refuses, not the model.

## Good to know

- **Results are sent to Google.** This includes the names of your running programs and folders, and any file it reads.
  On the free tier, Google uses that content to improve its products.
- **It sees only this moment.** If the laptop is not slow right now, expect a "weak evidence" answer.
- **The free tier allows few requests per minute.** A full investigation takes about 1 to 2 minutes. If you see
  `waiting>`, it continues by itself.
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
