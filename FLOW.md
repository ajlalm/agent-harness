# How the code flows

Describes the code as it is now: **Laptop Detective, an agent that finds out why your laptop is slow**. Updated at
every stage.

## The files

| File | Job |
|------|-----|
| `harness.py` | Talks to you and to Gemini, runs the loop, and saves the reports |
| `detective.py` | The six checks. They only read, and never change anything |
| `tools.py` | The list of all tools, the file tool, and the safety rules |
| `harness.cmd` | Starts `harness.py` when you type `harness` |
| `requirements.txt` | The one package we need: `psutil`, which reads RAM, CPU and disk numbers |
| `playground/` | The only folder where the agent may create, change or delete files |
| `playground/reports/` | One report for each investigation |
| `backups/` | Copies of files before they were changed or deleted. `log.txt` says where each came from |

## Where it starts

`python harness.py` runs the last lines of `harness.py`, which call `main()`. Then `main()`:

1. Calls `load_env()`, which copies the key from `.env` into the environment variables. A key already set in
   your terminal is used instead.
2. Makes sure `playground/` exists.
3. Waits for you to type a question, such as "Why is my laptop slow?"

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
Did the model ask for a tool?                   |
  |            |                                |
  no           yes                              |
  |            v                                |
  |        run_tool(call)      only ONE per step|
  |            |  a check reads the laptop, or  |
  |            |  manage_files works on a file: |
  |            |    safe_path() checks the path |
  |            |    approve() asks you          |
  |            +-- result added to the turn ----+
  v
the whole turn is added to history
  |
  v
main()                         prints the answer
  |
  v
save_report()                  saves the answer and the clues, if anything was checked
```

The agent gets at most `MAX_STEPS` (10) tool steps per message. After step 10 it may not use tools any more and must
answer with what it knows.

## What each tool does

| Tool | What it tells the agent | Changes anything? |
|------|-------------------------|-------------------|
| `check_memory` | Total, used and free RAM. RAM is the space for programs that are open now | No |
| `check_cpu` | How busy the processor is, measured for 3 seconds | No |
| `check_disk` | Used and free space on each drive | No |
| `list_top_programs` | The 10 programs that use the most RAM or CPU. 42 copies of `brave.exe` count as one | No |
| `find_large_folders` | The 10 biggest folders inside a folder. Stops after 30 seconds and says if it is not finished | No |
| `check_uptime` | Time since the last restart. On Windows, "Shut down" often does not count, but "Restart" does | No |
| `manage_files` | Lists, reads, creates, updates or deletes text files in `playground/` | Only after you say `y` |
| `out_of_scope` | Nothing. The agent calls it when no other tool fits | No |

## One full example

This is a real run. Your numbers will be different.

**You ask:** `Why is my laptop slow?`

| Step | The agent picks | The clue it gets | What the clue means |
|------|-----------------|------------------|---------------------|
| 1 | `check_memory` | 60.1% of 23.8 GB used | Enough RAM is free |
| 2 | `check_cpu` | 8.2% on average, busiest core 12.3% | The processor is almost resting |
| 3 | `check_disk` | `C:` is 83% full, 40.2 GB free | Getting full, but not a problem yet |
| 4 | `check_uptime` | 2 days and 1 hour | Restarted not long ago |
| 5 | `list_top_programs` by RAM | `brave.exe` uses 5,540 MB, `Code.exe` 2,991 MB | Big, but there is still free RAM |
| 6 | No tool. It answers | | |

**The final answer** (shortened):

```
Likely cause:       I did not find the cause of the slow performance.
Evidence:           RAM 60.1%, CPU 8.2%, C: 83% used, 2 days since the last restart
What you can do:    Close browser tabs you do not need. Check again while the laptop feels slow.
How sure I am:      Weak, because all numbers are well below the usual problem levels.
```

**The report** is saved as `playground/reports/2026-12-28-034915.md`, with your question, the answer and every clue.

Why "weak" is a good answer: the laptop was not slow at that moment, so there was nothing to find. A detective who
always names someone is a bad detective. **Ask while the laptop is slow** to get useful clues.

## The guard rails, in order

1. **Scope:** the first model call uses mode `ANY`, which forces a tool call. If the only tool is `out_of_scope`,
   `run_turn` returns the fixed `REFUSAL`. Later calls use mode `AUTO`, so the model can write its answer. The call
   after step 10 uses mode `NONE`, which forbids tools.
2. **Tools:** `run_tool` runs only functions listed in `TOOLS`. No tool can stop a program or change a setting.
3. **One clue at a time:** if the model asks for several tools at once, only the first one runs.
4. **Path:** `safe_path` follows `..` and links to the real place, then refuses anything outside `playground/`. It also
   refuses private files.
5. **Approval:** `approve` shows the change and waits for `y` before every create, update and delete.
6. **Backup:** `save_backup` keeps the old version before a file is changed or deleted.

The model never touches your laptop. It sends back a request such as "call `check_memory`", and `run_tool` decides
what happens.

## What each function does

| Function | Job | Changes files? |
|----------|-----|----------------|
| `main` | Setup, keyboard and screen | No |
| `load_env` | Reads `.env` | No |
| `run_turn` | The agent loop. Adds to `history` only when the turn succeeds | Through tools |
| `call_model` | One request to Gemini. The only network code | No |
| `save_report` | Writes the report | Yes, always a new file |
| `run_tool` | Finds and runs the requested tool, and turns errors into messages for the model | Through tools |
| `respond` | Packs a result in the format Gemini expects | No |
| `manage_files` | Sends each action to one of the file functions below | Through them |
| `list_files`, `read_file` | Look | No |
| `create_file` | New files only | Yes, after you approve. Never overwrites |
| `edit_file` | The "update" action. Replaces one piece of text | Yes, after you approve and a backup is saved |
| `delete_file` | Deletes one file, never a folder | Yes, after you approve and a backup is saved |
| `safe_path` | Refuses forbidden paths. Every file function calls it first | No |
| `is_private` | Recognises hidden and secret files by name | No |
| `approve` | Shows a change and asks you | No |
| `save_backup` | Copies a file into `backups/` and notes where it came from | Yes, only in `backups/` |
| `printable` | Replaces characters that could fake text on your screen | No |

## What `history` looks like

After one clue and an answer:

```python
[
    {"role": "user",  "parts": [{"text": "Is my RAM full?"}]},
    {"role": "model", "parts": [{"functionCall": {"name": "check_memory", "args": {}}}]},
    {"role": "user",  "parts": [{"functionResponse": {"name": "check_memory", "response": {"result": {...}}}}]},
    {"role": "model", "parts": [{"text": "No, 60% is used."}]},
]
```

The tool result has the role `user` even though you did not type it: it is information going *to* the model.
All of this is sent again on every call, which is why the token count grows.

## How the model knows its tools

`TOOLS` in `tools.py` lists each function and its parameters. `DECLARATIONS` turns that list and the functions'
docstrings into the format Gemini expects, and `call_model` sends it every time. So a docstring here is not only
a comment. It is an instruction the model reads.

## When something goes wrong

| Problem | Where it is caught | What happens |
|---------|--------------------|--------------|
| No API key | `main` | A message, and the program exits |
| Request that no tool can do | `run_turn` | A fixed refusal, and the message is not remembered |
| A check fails, you say no, forbidden path, bad edit | `run_tool` | `refused or failed>`, and the model is told why |
| One drive or program cannot be read | `detective.py` | It is reported or counted, and the check goes on |
| Too many requests (15 per minute on the free tier) | `call_model` | `error> Gemini returned HTTP 429`. Wait a minute, then ask again |
| Bad key, server error | `call_model` | `error> Gemini returned HTTP ...` |
| No internet, timeout, broken reply | `call_model` | `error> Could not reach Gemini: ...` |
| Prompt blocked, or reply cut off | `call_model` | `error> No reply...` or `error> Incomplete reply...` |
| No answer even after step 10 | `run_turn` | `error> Stopped after 10 steps...` |
| The report cannot be saved | `main` | `error> Could not save the report`. You still see the answer |
| You press Ctrl+C during a reply | `main` | `cancelled>`, and the chat continues |

After an `error>` or `cancelled>`, `history` is the same as before that message. **File changes already made
stay**, so the model may not remember an edit it made just before the error.

## Getting an old version back

Each update or delete saves the old file as `backups/<date>-<time>-<file name>`. `backups/log.txt` says which file it
came from. Copy it back to that place.
