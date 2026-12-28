"""The agent loop: ask the model, run the tools it asks for, repeat until it answers."""
import http.client
import json
import os
import sys
import urllib.error
import urllib.request
from pathlib import Path

from tools import DECLARATIONS, HOME, PLAYGROUND, run_tool

MODEL = "gemini-3.5-flash-lite"
URL = f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
MAX_STEPS = 20
SYSTEM = """You are a helpful coding assistant working in one folder, the workspace. Be concise.
Use your tools to list, read, create and edit files.
You must never delete anything, and you must not work around this, for example by emptying a file.
If you are asked to delete something, say that you are not allowed to."""


def load_env(path):
    """Copy KEY=value lines from a .env file into the environment. Variables already set win."""
    if not path.exists():
        return
    # utf-8-sig because Windows editors may put a hidden marker (BOM) at the start of the file.
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        name, equals, value = line.partition("=")
        if equals and not name.strip().startswith("#"):
            os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def call_model(history):
    """Send the whole conversation. Return (reply content, token usage)."""
    body = {
        "systemInstruction": {"parts": [{"text": SYSTEM}]},
        "contents": history,
        "tools": [{"functionDeclarations": DECLARATIONS}],
    }
    request = urllib.request.Request(
        URL,
        data=json.dumps(body).encode(),
        headers={"Content-Type": "application/json", "x-goog-api-key": os.environ["GEMINI_API_KEY"]},
    )
    try:
        with urllib.request.urlopen(request, timeout=120) as response:
            data = json.load(response)
    except urllib.error.HTTPError as error:
        raise RuntimeError(f"Gemini returned HTTP {error.code}: {error.read().decode(errors='replace')}") from error
    except (OSError, http.client.HTTPException, json.JSONDecodeError) as error:
        raise RuntimeError(f"Could not reach Gemini: {error}") from error

    if not data.get("candidates"):
        raise RuntimeError(f"No reply. Prompt feedback: {data.get('promptFeedback')}")
    candidate = data["candidates"][0]
    if candidate.get("finishReason") != "STOP" or not candidate.get("content", {}).get("parts"):
        raise RuntimeError(f"Incomplete reply. Finish reason: {candidate.get('finishReason')}")
    return candidate["content"], data.get("usageMetadata", {})


def run_turn(history, user_text):
    """Loop until the model answers without asking for a tool. Return (reply text, token usage)."""
    turn = [{"role": "user", "parts": [{"text": user_text}]}]
    for _ in range(MAX_STEPS):
        reply, usage = call_model(history + turn)
        turn.append(reply)  # kept unedited because it can carry thoughtSignature fields
        calls = [part["functionCall"] for part in reply["parts"] if "functionCall" in part]
        if not calls:
            history.extend(turn)  # saved only after the whole turn succeeds
            return "".join(part.get("text", "") for part in reply["parts"]), usage
        turn.append({"role": "user", "parts": [run_tool(call) for call in calls]})
    raise RuntimeError(f"Stopped after {MAX_STEPS} steps without a final answer.")


def main():
    load_env(HOME / ".env")
    if not os.environ.get("GEMINI_API_KEY"):
        sys.exit("Add GEMINI_API_KEY to .env first. See PLAN.md, 'Setup'.")
    folder = Path(sys.argv[1] if len(sys.argv) > 1 else ".").resolve()
    if folder == HOME:
        folder = PLAYGROUND
    if not folder.is_dir():
        sys.exit(f"Not a folder: {folder}")
    os.chdir(folder)  # the tools treat the current folder as the workspace
    history = []
    print(f"Chatting with {MODEL}. Type 'exit' to quit.\nWorkspace: {folder}")
    while True:
        try:
            user_text = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if user_text == "exit":
            break
        if not user_text:
            continue
        try:
            text, usage = run_turn(history, user_text)
        except RuntimeError as error:
            print(f"error> {error}\nThis message was forgotten, but any file changes it made are still there.")
            continue
        except KeyboardInterrupt:
            print("\ncancelled> This message was forgotten, but any file changes it made are still there.")
            continue
        print(f"\nai> {text}")
        print(f"[{len(history)} messages in history, {usage.get('promptTokenCount')} tokens sent]")


if __name__ == "__main__":
    main()
