# Agent harness

A small AI agent harness in plain Python, built from scratch to learn how agents work. It connects Google's
Gemini models to a set of file tools, with no agent framework and nothing to install beyond Python.

You type a request. The model asks for tools, the harness runs them and sends back the results, and this
repeats until the model has an answer.

```
you> Change bread to rye bread in notes.txt
  tool> read_file 'notes.txt'
  tool> edit_file 'notes.txt'

ai> I changed `bread` to `rye bread` in `notes.txt`.
```

This is a learning project in progress, not a finished product.

## Setup

You need Python 3.9 or newer (tested with 3.10 on Windows) and a Gemini API key from
[Google AI Studio](https://aistudio.google.com/apikey).

1. Clone this repository.
2. Copy `.env.example` to `.env` and put your key in it.
3. In the repository folder, run `python harness.py`.

Started there, the agent works in `playground/`, a safe place to try things.

## Use it on another folder

Give it the folder:

```
python harness.py path/to/folder
```

Or start it from inside that folder with `python path/to/harness.py`. On Windows, you can add the repository
folder to your PATH and type `harness` anywhere.

## What the agent can do

| Tool | What it does |
|------|--------------|
| `list_files` | Lists one folder |
| `read_file` | Reads a text file up to 100 KB |
| `create_file` | Creates a new file. Never overwrites one |
| `edit_file` | Replaces one piece of text, after saving the old version in `backups/` |

## Safety rules

These are enforced in code, in `tools.py`, not only in the prompt:

- There is no tool to delete, move or rename files, or to run commands.
- An edit cannot leave a file empty. It can remove text inside a file, and the old version stays in `backups/`.
- The agent cannot leave the folder it was started in.
- It cannot open `.git`, names that start with `.env`, or the harness's own files.

## Before you use it on real files

- **Files the agent reads are sent to Google.** On the free tier, Google uses that content to improve its products.
- **Other secrets are not blocked.** For example, it can read `prod.env` or `.ssh/id_rsa` if they are in the folder.
- **It does not ask before each change.** It prints each action as it happens.

## Tests

```
python -m unittest -b
```

They need no API key or network.

## Learn more

- [PLAN.md](PLAN.md): the learning plan, stage by stage, with exercises
- [FLOW.md](FLOW.md): how the code runs, from start to answer
- [AGENT.md](AGENT.md): each design decision, with its reasons and trade-offs
