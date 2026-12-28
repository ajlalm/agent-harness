# How the code flows

Describes the code as it is now: **agent loop with file tools and guard rails**. Updated at every stage.

## The files

| File | Job |
|------|-----|
| `harness.py` | Talks to you and to Gemini, and runs the loop |
| `tools.py` | Everything the agent can do to files, and the safety rules |
| `harness.cmd` | Starts `harness.py` when you type `harness` |
| `playground/` | Test folder |
| `backups/` | Old versions of edited files, and `log.txt` with where each came from. Created at the first edit |

## Where it starts

`python harness.py` runs the last lines of `harness.py`, which call `main()`. Then `main()`:

1. Calls `load_env()`, which copies the key from `.env` into the environment variables. A key already set in
   your terminal is used instead.
2. Chooses the **workspace**: the folder you gave, or else the folder you are in. If that is `d:\AI` itself, it
   uses `playground/`.
3. Moves into the workspace, then waits for you to type.

## The path of one message

```
main()                         reads what you type
  |
  v
run_turn(history, text)        starts a turn with your message
  |
  v
call_model(history + turn) <--------------------+   sends everything, plus the list of tools
  |                                             |
  v                                             |
First step, and no real tool asked for?         |
  |            |                                |
  no           yes --> fixed refusal, stop      |
  |                                             |
  v                                             |
Did the model ask for tools?                    |
  |            |                                |
  no           yes                              |
  |            v                                |
  |        run_tool(call)                       |
  |            |  safe_path() checks the path   |
  |            |  approve() asks you, if the    |
  |            |  tool would change a file      |
  |            |  the tool runs, or is refused  |
  |            +-- result added to the turn ----+
  v
the whole turn is added to history
  |
  v
main()                         prints the answer, waits for you again
```

The loop runs at most `MAX_STEPS` (20) times per message.

## The guard rails, in order

1. **Scope:** the first model call uses mode `ANY`, which forces a tool call. If the only tool is `out_of_scope`,
   `run_turn` returns the fixed `REFUSAL`. Later calls use mode `AUTO`, so the model can write its answer.
2. **Tools:** `run_tool` runs only functions listed in `TOOLS`.
3. **Path:** `safe_path` refuses anything outside the workspace, private files, and the harness's own files.
4. **Approval:** `approve` shows the change and waits for `y`.
5. **Backup:** `edit_file` saves the old version before it writes.

The model never touches a file. It sends back a request such as "call `edit_file` with these values", and
`run_tool` decides what happens.

## What each function does

| Function | Job | Changes files? |
|----------|-----|----------------|
| `main` | Setup, keyboard and screen | No |
| `load_env` | Reads `.env` | No |
| `run_turn` | The agent loop. Adds to `history` only when the turn succeeds | Through tools |
| `call_model` | One request to Gemini. The only network code | No |
| `run_tool` | Finds and runs the requested tool, and turns errors into messages for the model | Through tools |
| `safe_path` | Refuses forbidden paths. Every file tool calls it first | No |
| `is_private` | Recognises hidden and secret files by name | No |
| `approve` | Shows a change and asks you | No |
| `printable` | Replaces characters that could fake text on your screen | No |
| `out_of_scope` | What the model calls when no other tool fits | No |
| `list_files`, `read_file` | Look | No |
| `create_file` | New files only | Yes, after you approve. Never overwrites |
| `edit_file` | Replaces one piece of text | Yes, after you approve and a backup is saved |

## What `history` looks like

After "Create hello.py":

```python
[
    {"role": "user",  "parts": [{"text": "Create hello.py"}]},
    {"role": "model", "parts": [{"functionCall": {"name": "create_file", "args": {...}}}]},
    {"role": "user",  "parts": [{"functionResponse": {"name": "create_file", "response": {"result": "Created."}}}]},
    {"role": "model", "parts": [{"text": "I created hello.py."}]},
]
```

The tool result has the role `user` even though you did not type it: it is information going *to* the model.
All of this is sent again on every call, which is why `tokens sent` grows.

## How the model knows its tools

`TOOLS` in `tools.py` lists each function and its parameters. `DECLARATIONS` turns that list and the functions'
docstrings into the format Gemini expects, and `call_model` sends it every time. So a docstring here is not only
a comment. It is an instruction the model reads.

## When something goes wrong

| Problem | Where it is caught | What happens |
|---------|--------------------|--------------|
| No API key, or the folder does not exist | `main` | A message, and the program exits |
| Request that no tool can do | `run_turn` | A fixed refusal, and the message is not remembered |
| You say no, forbidden path, missing file, bad edit | `run_tool` | `refused or failed>`, and the model is told why |
| Bad key, rate limit, server error | `call_model` | `error> Gemini returned HTTP ...` |
| No internet, timeout, broken reply | `call_model` | `error> Could not reach Gemini: ...` |
| Prompt blocked, or reply cut off | `call_model` | `error> No reply...` or `error> Incomplete reply...` |
| Too many steps | `run_turn` | `error> Stopped after 20 steps...` |
| You press Ctrl+C during a reply | `main` | `cancelled>`, and the chat continues |

After an `error>` or `cancelled>`, `history` is the same as before that message. **File changes already made
stay**, so the model may not remember an edit it made just before the error.

## Getting an old version back

Each edit saves the old file as `backups/<date>-<time>-<file name>`. `backups/log.txt` says which file it came
from. Copy it back over the edited file.
