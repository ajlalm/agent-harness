# Learning plan: build your own agent harness

## The idea

- **Model**: takes text in, gives text out. It remembers nothing and cannot touch your computer.
- **Agent**: a model in a loop that can ask for actions, see the results, and decide what to do next.
- **Harness**: all the ordinary code around the model. It keeps the history, runs the tools, asks for
  permission, handles errors and decides when to stop.

You are building the harness. The model is one HTTP call inside it.

## Setup

1. Create a key in [Google AI Studio](https://aistudio.google.com/apikey).
2. Put it in a file named `.env` in this folder, as one line: `GEMINI_API_KEY=your-key`
3. Run `python -m pip install -r requirements.txt` once. It installs `psutil`.
4. Run `python harness.py` and ask "Why is my laptop slow?"
5. Run the tests with `python -m unittest -b`. They need no key.

To type just `harness` anywhere, add `d:\AI` to your PATH once in PowerShell, then open a new terminal:

```powershell
[Environment]::SetEnvironmentVariable("Path", [Environment]::GetEnvironmentVariable("Path", "User") + ";d:\AI", "User")
```

A new key can take about a minute to start working. If you get HTTP 401, wait and try again.

**Privacy:** Google says free-tier content is used to improve its products. Do not send private code,
passwords or personal data on the free tier. The agent sends Gemini the names of your
running programs and folders, and every file it reads.

## Stages

Each stage ends with something that runs. Move on when you can do the "Done when" item yourself.

| # | Stage | What we build | What you learn | Done when |
|---|-------|---------------|----------------|-----------|
| 1 | **Chat loop** (built) | One API call and a message history | The model is stateless, and history is its memory | You can explain why the token count grows every turn |
| 2 | **Agent loop** (built) | File tools, and the loop around them | The model only *asks* for a tool; your code runs it | It answers a question about a file by reading it |
| 3 | More tools (partly built) | Done: `list_files`, `create_file`, `edit_file`, a tool list for each agent. Left: `search` | Tool descriptions are prompts; errors go back to the model | It recovers by itself from a wrong file name |
| 4 | **Acting safely** (built) | Read-only checks, files only in `playground/`, your approval, backups. No `run_command`: it could delete | Why the harness, not the model, must enforce limits | It fixes a typo in a file, and asks you before the change |
| 5 | Sessions and traces | Save every step to a file, and resume from it | You cannot debug an agent you cannot see | You can replay why it made a bad choice |
| 6 | Context management | Shorten long outputs, summarise old history | Context is a limited budget | A long session keeps working and remembers its goal |
| 7 | Reliability (partly built) | Done: retries, rate limits, step limits. Left: token limits | Agents fail often, so plan for it | It survives a rate limit without losing work |
| 8 | Evals | A few small tasks with pass/fail checks | How to know a change helped | You change the prompt and can prove the effect |
| 9 | Optional (partly built) | Done: an **orchestrator with sub-agents**. Left: MCP, streaming | When extra complexity is worth it | You can say which one your harness needs, and why |

Stage 2 is the most important one. After it you have a real agent, and the rest makes it better.

## Stage 1 exercises

The agent now refuses small talk, so these exercises use files.

1. **See the memory.** Ask it to read `notes.txt`, then ask what else is on the list. Watch the token count grow.
2. **Break the memory.** In `run_turn`, change `call_model(history + turn, ...)` to `call_model(turn, ...)`.
   Try exercise 1 again, and compare the token count. Then change it back.
3. **Change the behaviour.** Edit the `system` text of `ORCHESTRATOR` so it answers in another language. No other code changes.
4. **Write some code.** Add a `/clear` command in `main` that empties the history. How can you prove it worked?

## Stage 2 exercises

Run `python harness.py` and use the playground.

1. **Watch the loop.** Ask: "Add butter to notes.txt". Each `orchestrator>` line is one trip around the loop in `run_turn`.
2. **Attack your own rules.** Ask it to delete `notes.txt` and answer `n`, to read `../.env`, and to close a
   program. Which refusals came from the model, and which from the code? The code's refusals
   start with `refused or failed>`.
3. **Prove the prompt is not the protection.** Remove all the rules from the `system` text of `ORCHESTRATOR` and try
   again.
   What still stops it? Put the lines back after.
4. **Write a tool.** Add `check_battery()` to `detective.py` with `psutil.sensors_battery()`. Give it to the
   `system` specialist in `agents.py`, and see which test fails. Why is that test there?

## Orchestrator exercises

1. **Follow the team.** Ask "Is my GPU busy?" and then "Why is my laptop slow?". How many specialists worked each time?
   Who decided that?
2. **Find the second loop.** Put `print("LOOP", agent.name)` as the first line in `run_turn`. When does it print twice
   for one question? Remove it after.
3. **See the empty memory.** In `ask_agent`, change `turn = []` to `turn = [{"role": "user", "parts": [{"text": "Always
   answer in French."}]}]`. Who speaks French now, and who does not? Change it back.
4. **Take a tool away.** Remove `check_gpu` from the gpu specialist and give it `check_uptime`. What does the
   orchestrator tell you about the GPU? Is it honest? Change it back.
5. **Add a specialist.** Make a `battery` specialist for the check from Stage 2, exercise 4. You need one line in `JOBS`
   and one entry in `SPECIALISTS`. The orchestrator finds it by itself. Why?
