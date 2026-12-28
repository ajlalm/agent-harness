# Agent harness

A small AI agent harness in plain Python, built from scratch to learn how agents work. It connects Google's
Gemini models to a set of file tools, with no agent framework and nothing to install beyond Python.

You type a request. The model asks for tools, the harness runs them and sends back the results, and this
repeats until the model has an answer.

```
you> Change bread to rye bread in notes.txt
  tool> read_file 'notes.txt'
  tool> edit_file 'notes.txt'
  | - bread
  | + rye bread
  Edit 'notes.txt'? [y/N] y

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
| `list_files` | Lists one folder, up to 500 names |
| `read_file` | Reads a text file up to 100 KB |
| `create_file` | Creates a new file, after you approve it. Never overwrites one |
| `edit_file` | Replaces one piece of text, after you approve it. Saves the old version in `backups/` |

That is all it does. General questions, chat and anything else that needs no file get a fixed refusal.

## Safety rules

These are enforced in code, not only in the prompt:

- Every message must start with a tool call. If no tool fits, the harness refuses, not the model.
- Every create and edit is shown to you first, and only happens if you answer `y`.
- There is no tool to delete, move or rename files, or to run commands.
- An edit cannot leave a file empty. It can remove text inside a file, and the old version stays in `backups/`.
- The agent cannot leave the folder it was started in.
- It cannot open hidden files (such as `.env`, `.git` and `.ssh`), common key files, or the harness's own files.

## Before you use it on real files

- **Files the agent reads are sent to Google.** On the free tier, Google uses that content to improve its products.
- **Secrets are recognised by file name only.** A password inside `notes.txt` would be sent.
- **Answers can still drift.** Once a file tool has run, only the prompt keeps the model's text on topic.

## Tests

```
python -m unittest -b
```

They need no API key or network.

## Learn more

- [PLAN.md](PLAN.md): the learning plan, stage by stage, with exercises
- [FLOW.md](FLOW.md): how the code runs, from start to answer
- [AGENT.md](AGENT.md): each design decision, with its reasons and trade-offs
