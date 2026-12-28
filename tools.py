"""Everything the agent can do. Nothing here deletes, you approve every change, and edits save the old version."""
from datetime import datetime
from pathlib import Path

HOME = Path(__file__).resolve().parent
PLAYGROUND = HOME / "playground"
BACKUPS = HOME / "backups"
MAX_READ_BYTES = 100_000
MAX_NAMES = 500
MAX_PREVIEW_LINES = 40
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
    """Turn a path from the model into a real one. Raise ValueError if the agent may not touch it."""
    # Checked before resolve(), which would contact another computer for a path like //server/share.
    if Path(path).anchor or ":" in path:
        raise ValueError("Use a path relative to the workspace folder.")
    if Path(path).is_reserved():  # Windows names such as NUL, where written text silently disappears
        raise ValueError("That is a special Windows name, not a file.")
    workspace = Path.cwd().resolve()
    full = (workspace / path).resolve()
    if not full.is_relative_to(workspace):
        raise ValueError("That path is outside the workspace folder.")
    if any(is_private(part) for part in full.relative_to(workspace).parts):
        raise ValueError("Hidden files and files that may hold secrets are off limits.")
    # Otherwise the agent could rewrite its own rules.
    if full.is_relative_to(HOME) and not full.is_relative_to(PLAYGROUND):
        raise ValueError("The harness's own files are off limits.")
    return full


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
        raise ValueError("That file already exists. Use edit_file to change it.")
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
        raise ValueError("Emptying a file counts as deleting it, which is not allowed.")
    data = edited.encode()
    removed = "\n".join("- " + line for line in old_text.splitlines())
    added = "\n".join("+ " + line for line in new_text.splitlines())
    approve(f"Edit {path!r}?", f"{removed}\n{added}")
    if file.read_bytes() != original:  # otherwise your own change would be lost, and not be in the backup
        raise ValueError("The file changed while waiting for approval. Read it again.")
    BACKUPS.mkdir(exist_ok=True)
    backup = BACKUPS / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{file.name}"
    with backup.open("xb") as output:
        output.write(original)
    with (BACKUPS / "log.txt").open("a", encoding="utf-8") as log:  # says where each backup came from
        log.write(f"{backup.name}\t{file}\n")
    file.write_bytes(data)
    return "Edited."


# Each tool with its parameters. The model reads these texts and the docstrings to decide what to call.
TOOLS = {
    out_of_scope: {},
    list_files: {"path": "Folder, relative to the workspace. Use . for the workspace itself."},
    read_file: {"path": "File, relative to the workspace."},
    create_file: {"path": "New file, relative to the workspace.", "content": "Full text of the file."},
    edit_file: {
        "path": "File, relative to the workspace.",
        "old_text": "Exact text to replace, with enough around it to be unique.",
        "new_text": "Text to put in its place.",
    },
}
FUNCTIONS = {function.__name__: function for function in TOOLS}
DECLARATIONS = [
    {
        "name": function.__name__,
        "description": function.__doc__,
        **({"parameters": {
            "type": "OBJECT",
            "properties": {name: {"type": "STRING", "description": text} for name, text in parameters.items()},
            "required": list(parameters),
        }} if parameters else {}),
    }
    for function, parameters in TOOLS.items()
]


def run_tool(call):
    """Run one functionCall from the model. Return the functionResponse part to send back."""
    name, args = call["name"], call.get("args") or {}
    print(f"  tool> {printable(name)} {args.get('path', '')!r}")
    try:
        if name not in FUNCTIONS:
            raise ValueError(f"There is no tool named {name}.")
        result = {"result": FUNCTIONS[name](**args)}
    except (OSError, ValueError, TypeError, AttributeError) as error:  # the model reads it and can try again
        print(f"  refused or failed> {printable(str(error))}")
        result = {"error": str(error)}
    response = {"name": name, "response": result}
    if "id" in call:
        response["id"] = call["id"]
    return {"functionResponse": response}
