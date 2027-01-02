# How the code flows

Describes the code as it is now: **Laptop Detective, a team of agents that finds out why your laptop is slow**. Updated
at every stage.

## The files

| File | Job |
|------|-----|
| `harness.py` | Talks to you and to Gemini, holds the orchestrator, runs the loop, and saves the reports |
| `agents.py` | The five specialists: their instructions, and which tools each one has |
| `detective.py` | The seven checks. They only read, and never change anything |
| `tools.py` | The file tool, the safety rules, and the code that runs any tool |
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

## The team

You talk only to the **orchestrator**. It is the boss: it cannot measure anything, it can only ask its team. A
**specialist** (also called a subagent) checks one area and reports back.

```
                          you
                           |
                      orchestrator              tools: ask_agent, manage_files, out_of_scope
                           |
     +----------+----------+----------+----------+
     |          |          |          |          |
  memory       cpu      storage      gpu      system
```

| Agent | Its tools | Most steps |
|-------|-----------|------------|
| orchestrator | `ask_agent`, `manage_files`, `out_of_scope` | 10 |
| memory | `check_memory`, `list_top_programs` | 4 |
| cpu | `check_cpu`, `list_top_programs` | 4 |
| storage | `check_disk`, `find_large_folders` | 4 |
| gpu | `check_gpu` | 4 |
| system | `check_uptime` | 4 |

An agent here is not a separate program. It is only three things: **instructions, a list of tools, and a step limit**
(the `Agent` class in `agents.py`). All six agents use the same model and the same loop.

## The path of one message

```
main()                              reads what you type
  |
  v
run_turn(history, text, ORCHESTRATOR)
  |
  v
call_model(history + turn) <---------------------------+  sends everything, plus THIS agent's tools
  |                                                    |
  v                                                    |
First step, and no real tool asked for?                |
  |            |                                       |
  no           yes --> fixed refusal, stop             |
  |                                                    |
  v                                                    |
Did the model ask for a tool?                          |
  |            |                                       |
  no           yes                                     |
  |            v                                       |
  |        run_tool(call, agent)    only ONE per step  |
  |            |                                       |
  |            +-- manage_files: safe_path() checks the path, approve() asks you
  |            |                                       |
  |            +-- ask_agent("memory", "How full is the RAM?")
  |            |      |                                |
  |            |      v                                |
  |            |   run_turn([], question, memory)      |  the SAME loop, one level deeper,
  |            |      |  check_memory, then            |  with an empty history
  |            |      |  list_top_programs, then an answer
  |            |      v                                |
  |            |   summary + clues                     |
  |            |                                       |
  |            +-- result added to the turn -----------+
  v
the whole turn is added to history
  |
  v
main()                              prints the answer
  |
  v
save_report()                       saves the answer and what each specialist found
```

The important trick: `ask_agent` is an ordinary tool, and inside it calls `run_turn` again. So a subagent is just
**a tool that contains another agent**.

When an agent has used all its steps, it may not use tools any more and must answer with what it knows.

## What each tool does

| Tool | What it tells the agent | Changes anything? |
|------|-------------------------|-------------------|
| `check_memory` | Total, used and free RAM. RAM is the space for programs that are open now | No |
| `check_cpu` | How busy the processor is, measured for 3 seconds | No |
| `check_disk` | Used and free space on each drive | No |
| `list_top_programs` | The 10 programs that use the most RAM or CPU. 42 copies of `brave.exe` count as one | No |
| `find_large_folders` | The 10 biggest folders inside a folder. Stops after 30 seconds and says if it is not finished | No |
| `check_gpu` | How busy the graphics chip is, its memory use, and the 5 programs that use it most | No |
| `check_uptime` | Time since the last restart. On Windows, "Shut down" often does not count, but "Restart" does | No |
| `ask_agent` | What one specialist found: its summary, and the clues (raw numbers) behind it | No |
| `manage_files` | Lists, reads, creates, updates or deletes text files in `playground/` | Only after you say `y` |
| `out_of_scope` | Nothing. The orchestrator calls it when no other tool fits | No |

## One full example

This is a real run on a healthy laptop. Your numbers will be different.

**You ask:** `Why is my laptop slow?`

| Step | The orchestrator asks | The specialist checks | It reports back |
|------|-----------------------|-----------------------|-----------------|
| 1 | cpu | `check_cpu`, `list_top_programs` | 51.2% on average. No problem |
| 2 | memory | `check_memory`, `list_top_programs` | 78% used, below the 85% limit. No problem |
| 3 | storage | `check_disk` | `C:` has 42.5 GB free. No problem |
| 4 | gpu | `check_gpu` | 16% busy. No problem |
| 5 | system | `check_uptime` | 4 days since the last restart. No problem |
| 6 | Nobody. It answers | | |

The order can change, because the orchestrator decides who to ask next.

**The final answer** (shortened):

```
Likely cause:       not found
Evidence:           CPU 51.2%, RAM 78%, C: 82% full, GPU 16%, 4 days since the last restart
What you can do:    Close browser tabs you do not use. Restart the laptop.
How sure I am:      Weak, because no specialist found a problem. Memory is closest to its limit.
```

**The report** is saved in `playground/reports/`, with your question, the answer, and every specialist's summary and
clues.

Why "not found" is a good answer: a detective who always names someone is a bad detective. **Ask while the laptop is
slow** to get useful clues.

### How to read the screen

```
  orchestrator> ask_agent {"agent": "memory", ...}     the orchestrator uses a tool
  memory> check_memory {}                              the memory specialist uses a tool
  clue> {"used_percent": 78.0, ...}                    the raw result
  memory says> There is no problem ...                 the specialist's summary
  waiting> ... Trying again in 20 seconds.             Google's free limit was reached. It goes on by itself
```

## The guard rails, in order

1. **Scope:** the first model call uses mode `ANY`, which forces a tool call. If the only tool is `out_of_scope`,
   `run_turn` returns the fixed `REFUSAL`. Later calls use mode `AUTO`, so the model can write its answer. The call
   after the last step uses mode `NONE`, which forbids tools.
2. **Tools:** `run_tool` runs only the tools of the agent that asks. The memory specialist cannot touch files, even if it
   tries. No tool of any agent can stop a program or change a setting.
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
| `call_model` | One request to Gemini, tried again if Google is busy. The only network code | No |
| `retry_delay` | Decides if waiting helps, and how long | No |
| `ask_agent` | Runs one specialist, and returns its summary and clues | No |
| `tool_results` | Picks the tool results out of a turn | No |
| `specialist` | Builds one specialist. In `agents.py` | No |
| `save_report` | Writes the report | Yes, always a new file |
| `declare` | Describes an agent's tools to Gemini | No |
| `run_tool` | Runs the tool if this agent has it, and turns errors into messages for the model | Through tools |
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

The orchestrator's history, after it asked one specialist and answered:

```python
[
    {"role": "user",  "parts": [{"text": "Is my RAM full?"}]},
    {"role": "model", "parts": [{"functionCall": {"name": "ask_agent", "args": {"agent": "memory", ...}}}]},
    {"role": "user",  "parts": [{"functionResponse": {"name": "ask_agent", "response": {"result": {...}}}}]},
    {"role": "model", "parts": [{"text": "No, 60% is used."}]},
]
```

The tool result has the role `user` even though you did not type it: it is information going *to* the model.
All of this is sent again on every call, which is why the token count grows.

Each specialist starts with an **empty** history and sees only the question it was asked. It does not see your chat, and
its history is thrown away after its answer. Only the summary and the clues come back.

## How the model knows its tools

Each `Agent` has a `tools` list with its functions and their parameters. `declare` turns that list and the functions'
docstrings into the format Gemini expects, and `call_model` sends it every time. So a docstring here is not only
a comment. It is an instruction the model reads.

## When something goes wrong

| Problem | Where it is caught | What happens |
|---------|--------------------|--------------|
| No API key | `main` | A message, and the program exits |
| Request that no tool can do | `run_turn` | A fixed refusal, and the message is not remembered |
| A check fails, you say no, forbidden path, bad edit | `run_tool` | `refused or failed>`, and the model is told why |
| One drive or program cannot be read | `detective.py` | It is reported or counted, and the check goes on |
| A specialist fails, or answers without a check | `run_tool` | The orchestrator is told, and goes on with the others |
| Too many requests this minute, or Google is overloaded | `call_model` | `waiting>`, then it tries again by itself, at most 5 tries |
| The free limit for the whole day is used up | `call_model` | `error> Gemini returned HTTP 429`. Waiting a minute does not help |
| Bad key, other server error | `call_model` | `error> Gemini returned HTTP ...` |
| No internet, timeout, broken reply | `call_model` | `error> Could not reach Gemini: ...` |
| Prompt blocked, or reply cut off | `call_model` | `error> No reply...` or `error> Incomplete reply...` |
| No answer even after the last step | `run_turn` | `error> The orchestrator agent stopped after 10 steps...` |
| The report cannot be saved | `main` | `error> Could not save the report`. You still see the answer |
| You press Ctrl+C during a reply | `main` | `cancelled>`, and the chat continues |

After an `error>` or `cancelled>`, `history` is the same as before that message. **File changes already made
stay**, so the model may not remember an edit it made just before the error.

## Getting an old version back

Each update or delete saves the old file as `backups/<date>-<time>-<file name>`. `backups/log.txt` says which file it
came from. Copy it back to that place.
