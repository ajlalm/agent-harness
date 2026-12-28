"""Everything the agent can do. Files change only inside playground/, only if you agree, and never without a backup."""
import json
from datetime import datetime
from pathlib import Path

import detective

HOME = Path(__file__).resolve().parent
PLAYGROUND = HOME / "playground"
BACKUPS = HOME / "backups"
MAX_READ_BYTES = 20_000
MAX_NAMES = 100
MAX_PREVIEW_LINES = 40
MAX_SHOWN = 300
KEY_FILES = {"id_rsa", "id_dsa", "id_ecdsa", "id_ed25519"}
KEY_SUFFIXES = {".pem", ".key", ".pfx", ".p12"}


def printable(text):
    """Replace control characters, which could hide or fake text in the terminal."""
    return "".join(c if c.isprintable() or c in "\n\t" else "?" for c in text.replace("\r\n", "\n"))


def approve(question, preview):
    """Show a change and ask the user. Raise ValueError unless they say yes."""
    lines = printable(preview).split("\n")
    for line in lines[:MAX_PREVIEW_LINES]:
        print(f"  | {line}")
    if len(lines) > MAX_PREVIEW_LINES:
        print(f"  | ... and {len(lines) - MAX_PREVIEW_LINES} more lines")
    try:
        answer = input(f"  {question} [y/N] ")
    except EOFError:  # nobody is there to answer
        answer = ""
    if answer.strip().lower() not in ("y", "yes"):
        raise ValueError("The user said no. Do not try this again or in another way.")


def is_private(name):
    """Hidden files (settings, .git, .ssh) and files that usually hold passwords or keys."""
    name = name.lower()
    return (
        name.startswith(".")
        or ".env" in name
        or name in KEY_FILES
        or Path(name).suffix in KEY_SUFFIXES
        or Path(name).stem in ("credentials", "secrets")
    )


def safe_path(path):
    """Turn a path from the model into a real one inside playground/. Raise ValueError for anything else."""
    # Checked before resolve(), which would contact another computer for a path like //server/share.
    if Path(path).anchor or ":" in path:
        raise ValueError("Use a path relative to the playground folder.")
    if Path(path).is_reserved():  # Windows names such as NUL, where written text silently disappears
        raise ValueError("That is a special Windows name, not a file.")
    playground = PLAYGROUND.resolve()
    full = (playground / path).resolve()  # follows .. and links, so the check below sees the real place
    if not full.is_relative_to(playground):
        raise ValueError("That path is outside the playground folder.")
    if any(is_private(part) for part in full.relative_to(playground).parts):
        raise ValueError("Hidden files and files that may hold secrets are off limits.")
    return full


def save_backup(file, data):
    """Keep a copy of a file before it changes. log.txt says where each copy came from."""
    BACKUPS.mkdir(exist_ok=True)
    backup = BACKUPS / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{file.name}"
    with backup.open("xb") as output:
        output.write(data)
    with (BACKUPS / "log.txt").open("a", encoding="utf-8") as log:
        log.write(f"{backup.name}\t{file}\n")


def out_of_scope():
    """Call this when the request, or part of it, needs anything the other tools cannot do."""
    return "Do not do that part. Tell the user it is outside what your tools can do."


def list_files(path):
    """List the files and folders directly inside a folder. Folder names end with a slash."""
    names = sorted(item.name + ("/" if item.is_dir() else "") for item in safe_path(path).iterdir())
    if len(names) > MAX_NAMES:
        names = names[:MAX_NAMES] + [f"... and {len(names) - MAX_NAMES} more"]
    return names


def read_file(path):
    """Read a text file. Always read a file before editing it."""
    file = safe_path(path)
    # shortcut: big files are refused, add reading by line range when the agent needs them.
    if file.stat().st_size > MAX_READ_BYTES:
        raise ValueError(f"File is larger than {MAX_READ_BYTES} bytes.")
    return file.read_bytes().decode()


def create_file(path, content):
    """Create a new text file, and any missing folders. Fails if the file already exists."""
    file = safe_path(path)
    data = content.encode()
    if file.exists():
        raise ValueError("That file already exists. Use the update action to change it.")
    approve(f"Create {path!r}?", content)
    file.parent.mkdir(parents=True, exist_ok=True)
    with file.open("xb") as output:  # "x" fails if the file exists, so this can never overwrite
        output.write(data)
    return "Created."


def edit_file(path, old_text, new_text):
    """Replace one piece of text in a file. old_text must match exactly and appear only once."""
    file = safe_path(path)
    original = file.read_bytes()
    text = original.decode()
    if "\r\n" in text:  # keep Windows line endings, which models usually write as \n
        old_text, new_text = (s.replace("\r\n", "\n").replace("\n", "\r\n") for s in (old_text, new_text))
    if text.count(old_text) != 1:
        raise ValueError(f"old_text must appear exactly once, but appears {text.count(old_text)} times.")
    edited = text.replace(old_text, new_text)
    if not edited.strip():
        raise ValueError("That would empty the file. Use the delete action instead.")
    data = edited.encode()
    removed = "\n".join("- " + line for line in old_text.splitlines())
    added = "\n".join("+ " + line for line in new_text.splitlines())
    approve(f"Edit {path!r}?", f"{removed}\n{added}")
    if file.read_bytes() != original:  # otherwise your own change would be lost, and not be in the backup
        raise ValueError("The file changed while waiting for approval. Read it again.")
    save_backup(file, original)
    file.write_bytes(data)
    return "Updated."


def delete_file(path):
    """Delete one file, after the user agrees and a copy is saved."""
    file = safe_path(path)
    if not file.is_file():
        raise ValueError("Only an existing file can be deleted, not a folder.")
    original = file.read_bytes()
    approve(f"DELETE {path!r}?", f"{len(original)} bytes. A copy will be kept in backups/.")
    if file.read_bytes() != original:
        raise ValueError("The file changed while waiting for approval. Ask again.")
    save_backup(file, original)
    file.unlink()
    return "Deleted."


def manage_files(action, path, content="", old_text="", new_text=""):
    """Work with text files inside the playground folder only. Read a file before you update it.
    The harness asks the user before every create, update and delete, so do not ask yourself."""
    if action == "list":
        return list_files(path)
    if action == "read":
        return read_file(path)
    if action == "create":
        return create_file(path, content)
    if action == "update":
        return edit_file(path, old_text, new_text)
    if action == "delete":
        return delete_file(path)
    raise ValueError("action must be list, read, create, update or delete.")


# Each tool with its parameters. The model reads these texts and the docstrings to decide what to call.
TOOLS = {
    out_of_scope: {},
    detective.check_memory: {},
    detective.check_cpu: {},
    detective.check_disk: {},
    detective.list_top_programs: {"sort_by": "ram or cpu."},
    detective.find_large_folders: {"path": r"Full path of a folder, such as C:\ or C:\Users. Use ~ for the user's own folder."},
    detective.check_uptime: {},
    manage_files: {
        "action": "list, read, create, update or delete.",
        "path": "File or folder, relative to playground. Use . for playground itself.",
        "content": "Only for create: full text of the new file.",
        "old_text": "Only for update: exact text to replace, with enough around it to be unique.",
        "new_text": "Only for update: text to put in its place.",
    },
}
FUNCTIONS = {function.__name__: function for function in TOOLS}
CHECKS = {name for name, function in FUNCTIONS.items() if function.__module__ == "detective"}
DECLARATIONS = [
    {
        "name": function.__name__,
        "description": function.__doc__,
        **({"parameters": {
            "type": "OBJECT",
            "properties": {name: {"type": "STRING", "description": text} for name, text in parameters.items()},
            # A parameter with a default value in the function is optional.
            "required": list(parameters)[: len(parameters) - len(function.__defaults__ or ())],
        }} if parameters else {}),
    }
    for function, parameters in TOOLS.items()
]


def respond(call, result):
    """Wrap a result as the functionResponse part that answers this call."""
    response = {"name": call["name"], "response": result}
    if "id" in call:
        response["id"] = call["id"]
    return {"functionResponse": response}


def run_tool(call):
    """Run one functionCall from the model. Return the functionResponse part to send back."""
    name, args = call["name"], call.get("args") or {}
    print(f"  tool> {printable(name)} {printable(json.dumps(args, ensure_ascii=False))[:MAX_SHOWN]}")
    try:
        if name not in FUNCTIONS:
            raise ValueError(f"There is no tool named {name}.")
        result = {"result": FUNCTIONS[name](**args)}
        if name in CHECKS:
            print(f"  clue> {printable(json.dumps(result['result'], ensure_ascii=False))[:MAX_SHOWN]}")
    except Exception as error:  # no tool may crash the chat: the model reads the error and can try again
        print(f"  refused or failed> {printable(str(error))}")
        result = {"error": str(error)}
    return respond(call, result)
