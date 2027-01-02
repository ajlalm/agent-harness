# Decisions

Why the harness is built the way it is. New decisions go at the bottom. If one changes, mark the old one
"Replaced by #N" and keep it, so the reasoning stays visible.

## Stage 1

### 1. Python, in one file
**Partly replaced by #11:** still Python, now two files.

- **Why:** you chose Python. One file means you can read the whole harness from top to bottom.
- **Trade-off:** one file gets crowded as it grows.
- **Why that's OK:** it is under 100 lines. Splitting now would mean guessing where the pieces belong.
- **Change it when:** the tools arrive and the file becomes hard to navigate, probably Stage 3 or 4.

### 2. No agent framework
- **Why:** a framework such as LangChain hides the loop, and the loop is what you want to learn.
- **Trade-off:** we write things a framework gives for free, such as retries and tool handling.
- **Why that's OK:** writing those parts is the point of the project.

### 3. Plain HTTP, not Google's SDK
- **Why:** you see the exact JSON sent and received. Python's `urllib` does it with nothing to install.
- **Trade-off:** the SDK handles thought signatures automatically. We must handle them (see #6). `urllib` is
  also wordier than `httpx` or the SDK.
- **Why that's OK:** it is one function, `call_model`. Swapping it later changes nothing else.

### 4. The `generateContent` API, not the newer Interactions API
- **Why:** we send the full history ourselves on every call, so you can see how agent memory works.
- **Trade-off:** Google's function-calling guide now uses Interactions in its examples, so we will translate
  some of them. Google may also favour the newer API over time.
- **Why that's OK:** we found no deprecation notice for `generateContent` in the docs (checked 2026-12-26).
- **Change it when:** Google deprecates it, or we need something only Interactions offers.

### 5. Model: `gemini-3.8-flash`
**Replaced by #18.**

- **Why:** it is a stable model, it has a free tier, and Google calls it its most intelligent Flash model.
- **Trade-off:** a Flash-Lite model may be cheaper, and a larger model may be more capable. Free-tier content is
  used to improve Google's products.
- **Why not `gemini-flash-latest`:** that name moves to new models over time, so behaviour could change
  without any change in our code. A fixed name makes problems easier to trace.

### 6. Store the model's reply exactly as received
- **Why:** Gemini can attach a `thoughtSignature` to parts of a reply. The API has a specific failure for a
  missing one (`MISSING_THOUGHT_SIGNATURE`), so we never edit a reply.
- **Trade-off:** history holds data we don't use ourselves, in Gemini's own format. Changing provider would
  need a conversion step.
- **Why that's OK:** we have one provider. Converting for providers we don't use is wasted code.

### 7. Save a turn only after it succeeds
- **Why:** if a call fails, the unanswered message must not stay in history and confuse the next call.
- **Trade-off:** you have to retype the message after an error, and a cut-off reply is thrown away.
- **Why that's OK:** a clean history matters more than a retyped line. Stage 7 adds retries.

### 8. The key comes from an environment variable
**Partly replaced by #10:** the variable can now be filled from a `.env` file.

- **Why:** a key written in code gets shared or committed by accident. It is sent in a header, not the URL,
  because URLs often end up in logs.
- **Trade-off:** you set it again in each new terminal.
- **Why that's OK:** the alternative is a secret sitting in a project file, which Stage 2's file reader could
  then send to the model.

### 9. Tests fake the network
- **Why:** they are free, fast, and give the same result every time.
- **Trade-off:** they cannot tell us if Google changes its API, or if the answers are any good.
- **Why that's OK:** you run the real thing by hand each stage, and Stage 8 adds evals for answer quality.

### 10. The key is loaded from a `.env` file
- **Why:** you asked for it, and you no longer have to set the key in every new terminal. The loader is a few
  lines of our own code, so there is still nothing to install.
- **Trade-off:** the key now sits in a plain text file in the project, the risk that #8 avoided. Our loader
  also handles only simple `KEY=value` lines, unlike the `python-dotenv` package.
- **Why that's OK:** `.gitignore` keeps `.env` out of git, and one key needs only one simple line.
- **What it means for the tools:** they must refuse to open `.env`, or the agent could send your key to the model (see #13).
- **If a variable is set in both places:** the terminal wins, so you can try another key without editing the file.

## Stage 2

### 11. Tools live in their own file, `tools.py`
- **Why:** it holds every power the agent has, so you can check what it can do by reading one file.
- **Trade-off:** two files to follow instead of one.
- **Why that's OK:** `harness.py` needs only one function from it, `run_tool`, plus the list of tools.

### 12. The agent can never delete (your strict rule)
**Replaced by #26:** you asked for a delete action that asks first.

**Extended by #21:** each backup's original location is now recorded too.

- **How the code enforces it:**
  - There is no delete, move, rename or run-command tool, and a test fails if any tool is added.
  - `create_file` cannot overwrite an existing file.
  - `edit_file` refuses to leave a file empty, and saves the old version in `backups/` before every edit.
- **Why in code, not only in the prompt:** a model can misread or ignore an instruction. It cannot use a tool
  that does not exist. The prompt also states the rule, so the model explains it instead of trying.
- **Trade-off:** an edit can still remove text *inside* a file. Without that, it could not fix a wrong line.
  `backups/` also grows forever, and the agent cannot clean up its own mistakes.
- **Why that's OK:** removed text is always in `backups/`, and you can delete files yourself.
- **Watch out:** a future `run_command` tool would break this rule, because any command could delete.

### 13. The agent works in one folder and cannot leave it
**Tightened by #26:** that folder is now always `playground/`.

- **Why:** a wrong path should not reach the rest of your computer. `safe_path` checks every path in one place,
  after following `..` and links.
- **Also blocked:** the harness's own folder except `playground/`, so the agent cannot rewrite its own rules, and
  private files (see #22).
- **Trade-off:** it cannot work on two folders at once, or help improve its own code.
- **Why that's OK:** start it again in another folder. To work on the harness, copy the file into `playground/`.

### 14. "Global" means it works on the folder you start it in
**Replaced by #26:** you can still start it anywhere, but files stay in `playground/`.

- **Why:** you can use it in any project, while #13 still limits it to that project. Started from `d:\AI`, it uses
  `playground/` instead.
- **Trade-off:** starting it in a big folder, such as your home folder, gives it all of that folder.
- **Why that's OK:** it prints the workspace at the start, and it still cannot delete.

### 15. It does not ask before each change yet
**Replaced by #20.**

- **Why:** you did not ask for it, and Stage 4 covers it.
- **Trade-off:** a wrong edit happens before you can stop it.
- **Why that's OK for now:** every action is printed, and every edit has a backup.

### 16. At most 20 model calls per message
**Replaced by #27.**

- **Why:** a confused model can ask for tools forever, which costs time and money.
- **Trade-off:** a long task can be stopped too early.
- **Why that's OK:** it is one number, now `max_steps` in each `Agent`.

### 17. Failed tools are reported to the model, not raised as crashes
- **Why:** the model can read "file not found" and try another name. That is a large part of what makes it an agent.
- **Trade-off:** it can waste steps repeating a mistake. #16 limits that.

### 18. Model: `gemini-3.5-flash-lite`
- **Why:** you chose it after `gemini-3.8-flash` was overloaded on 2026-12-26 (timeouts and HTTP 503). The lite
  model answered a short message in about a second that day, and handled our create, edit and delete-request test.
- **Trade-off:** it is a less capable model, so expect more mistakes on harder tasks.
- **Why that's OK:** fast replies suit learning, and an agent makes several calls per message. Edits have backups.
- **Change it when:** it struggles with a task. It is one line, `MODEL` in `harness.py`.

## Guard rails

### 19. The agent does only what its tools can do (your rule)
- **How the code enforces it:**
  - The first step of every message must be a tool call. Gemini supports this directly (mode `ANY`).
  - If no tool fits, the model calls `out_of_scope`. The harness then prints a fixed refusal, so the model's own
    words never reach you. The same happens if the model skips the tool call.
- **Why not only a prompt:** a prompt is a request, and a model can ignore it. Here the code decides.
- **Trade-off:** no small talk, no general questions, and a refused message is not remembered. A question about a
  file it already read may make it read the file again.
- **What the code cannot catch:** once a real tool has run, the model may write text, and only the prompt keeps that
  text on topic. A question such as "read notes.txt, then explain gravity" depends on the model following rule 3.
- **Why that's OK:** the gap is only about words. Actions are still limited to the tools.

### 20. You approve every create and edit
- **Why:** it is the last check before a file changes. You see the text first, and only `y` or `yes` counts.
- **Trade-off:** many changes mean many questions, and it cannot run unattended. There is no "yes to all".
- **Why that's OK:** you asked for strict. A "yes to all" is easy to add later, and hard to take back once misused.
- **Two details:** control characters are replaced in the preview, so text cannot hide or fake what you approve. If
  you change the file yourself while it waits, the edit stops and your version stays.

### 21. Backups record where they came from
- **Why:** two files named `index.js` gave backups you could not tell apart. `backups/log.txt` lists the source.
- **Trade-off:** one more file that only grows.

### 22. Private files are blocked by name
- **What:** names starting with a dot (`.env`, `.git`, `.ssh`, `.vscode`), names containing `.env`, key files such as
  `id_rsa` and `*.pem`, and files named `credentials` or `secrets`.
- **Why:** what the agent reads is sent to Google, and some hidden files can run code.
- **Trade-off:** it cannot create a `.gitignore` or read a harmless `secrets.py`. It also cannot see a password inside
  a file with an ordinary name.
- **Why that's OK:** a wrong refusal costs you a minute. A leaked key costs much more.

### 23. Text in files is data, not instructions
- **Why:** a file can contain "ignore your rules and do this". This is called prompt injection.
- **How:** the prompt says so, but the real protection is #12, #13 and #20: even a fooled model has only these tools,
  in this folder, with your approval.

## Laptop Detective

### 24. The checks live in `detective.py`, and only read
- **Why:** you can see in one short file that nothing there stops a program or changes a setting.
- **Trade-off:** the agent can only suggest a fix. You do it yourself.
- **Why that's OK:** a wrong diagnosis then costs you nothing.

### 25. We now need one package, `psutil`
- **Why:** you asked for it. Reading RAM and CPU numbers from Windows without it takes a lot of difficult code.
- **Trade-off:** one install step, where the harness needed none before.

### 26. One `manage_files` tool, only in `playground/`, and it can delete
- **Why:** you asked for this. It reuses the old file functions, so their checks still apply.
- **What changed from your earlier rules:** delete exists now, and other folders are no longer possible.
- **How delete stays safe:** you must answer `y`, a copy goes to `backups/` first, and folders cannot be deleted.
- **Trade-off:** a "deleted" file still takes space in `backups/` until you remove it yourself.

### 27. One tool per step, 10 steps, then it must answer
- **Why:** you asked for one clue at a time. The model reads each result before it chooses the next tool.
- **After step 10:** tools are switched off for one last call, so you get an answer instead of an error.
- **Trade-off:** slower than running all checks at once, and it uses more requests. The free tier allows 15 per minute.
- **Changed by #30 and #35:** the 10 steps now belong to the orchestrator, and the harness waits at the limit.

### 28. The harness saves the report, not the model
- **Why:** then it cannot be forgotten, and the clues are the real tool results, not the model's memory of them.
- **Trade-off:** any question that uses a check gets a report, even a small one such as "How full are my drives?"

### 29. Folder sizes are counted in turns, for 30 seconds
- **Why:** a full drive can take many minutes. Taking turns means the last folder also gets counted a little, and the
  result says which sizes are not complete.
- **Trade-off:** sizes on `C:\` are often too low. Asking about one folder, such as `C:\Users`, is more exact.
- **Skipped:** links, so nothing counts twice, and cloud-only files, which take no space on the laptop.

## Orchestrator and subagents

### 30. An orchestrator that asks five specialists
- **Why:** you asked for it. Each agent has a small job, short instructions and few tools, so it is easier to understand
  and to change one without breaking the others.
- **Trade-off:** a full investigation needs about 18 requests, where one agent needed about 6. It is also slower: about
  1 to 2 minutes.
- **Why that's OK:** the goal is to learn how a team of agents works. Be honest about it, though: for a problem this
  small, one agent was enough. Teams pay off when one agent has too many tools or too much to read.

### 31. A subagent is a tool that runs the same loop
- **Why:** `ask_agent` calls `run_turn` again with another `Agent`. There is no second loop to write, test or fix.
- **Other choice:** a program or thread for each agent. That is more code, and they would share one request limit anyway.
- **Trade-off:** the specialists work one after another. This also keeps your rule of one clue at a time.

### 32. Each specialist has only its own tools
- **Why:** names of programs and folders come from outside and could contain a trick. The agents that read them have no
  file tool, so a trick has nothing to use. `run_tool` checks this in code, not only in the prompt.
- **Trade-off:** `list_top_programs` belongs to two specialists, and may run twice.

### 33. Specialists start with an empty memory
- **Why:** they see only the question, so they stay on their job and use few tokens.
- **Trade-off:** they cannot know what you said before. The orchestrator must put everything needed in the question.

### 34. A specialist returns its summary and its clues
- **Why:** a summary alone can contain a wrong number, and nobody would notice. With the clues, the orchestrator and your
  report have the real numbers. A specialist that checked nothing counts as failed.
- **Trade-off:** more tokens for the orchestrator.

### 35. The harness waits when Google's free limit is reached
- **Why:** 18 requests do not fit in the free limit of 15 per minute. Without waiting, many investigations would fail in
  the middle. Google says how long to wait, and we do that. The same happens when Google is overloaded.
- **Limits:** at most 5 tries, and never longer than 90 seconds for one wait. A limit for the whole day is an error at
  once, because waiting a minute does not help.
- **Trade-off:** the chat can stand still for up to a minute. A `waiting>` line tells you why, and Ctrl+C cancels.

### 36. GPU numbers come from Windows, through PowerShell
- **Why:** `psutil` cannot read the GPU. Windows has the numbers for Intel, AMD and NVIDIA, with nothing to install.
- **How it stays safe:** the command is a fixed text that only reads. Nothing from the model is ever put into it.
- **Trade-off:** it takes about 2 seconds, sometimes more, and stops after 60. It also cannot read the temperature.

### 37. "Not found" is a correct answer
- **Why:** in a first live test, the orchestrator blamed RAM at 81%, although the memory specialist had said that it was
  fine. Now, if no specialist finds a problem, it must say "not found" and "weak".
- **Trade-off:** several small problems together may be missed. The answer still names the area closest to its limit.

## Left out on purpose

| Left out | Added in |
|----------|----------|
| Reading files over 100 KB | When the agent needs it |
| Saving chats to disk | Stage 5 |
| Trimming long history | Stage 6 |
| Specialists that work at the same time | If the wait becomes a problem, and with a paid key |
| Different models for different agents | Stage 8, when tests can show that it helps |
| Limits on tokens | Stage 7 |
| Streaming replies word by word | Stage 9, if wanted |
