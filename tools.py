"""Everything the agent can do to your files. Nothing here deletes, and every edit saves the old version first."""
from datetime import datetime
from pathlib import Path

HOME = Path(__file__).resolve().parent
PLAYGROUND = HOME / "playground"
BACKUPS = HOME / "backups"
MAX_READ_BYTES = 100_000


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
    parts = [part.lower() for part in full.relative_to(workspace).parts]
    if any(part.startswith(".env") or part == ".git" for part in parts):
        raise ValueError("Secret files (.env) and .git are off limits.")
    # Otherwise the agent could rewrite its own rules.
    if full.is_relative_to(HOME) and not full.is_relative_to(PLAYGROUND):
        raise ValueError("The harness's own files are off limits.")
    return full


def list_files(path):
    """List the files and folders directly inside a folder. Folder names end with a slash."""
    return sorted(item.name + ("/" if item.is_dir() else "") for item in safe_path(path).iterdir())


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
    BACKUPS.mkdir(exist_ok=True)
    backup = BACKUPS / f"{datetime.now():%Y%m%d-%H%M%S-%f}-{file.name}"
    with backup.open("xb") as output:
        output.write(original)
    file.write_bytes(data)
    return "Edited."


# Each tool with its parameters. The model reads these texts and the docstrings to decide what to call.
TOOLS = {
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
        "parameters": {
            "type": "OBJECT",
            "properties": {name: {"type": "STRING", "description": text} for name, text in parameters.items()},
            "required": list(parameters),
        },
    }
    for function, parameters in TOOLS.items()
]


def run_tool(call):
    """Run one functionCall from the model. Return the functionResponse part to send back."""
    name, args = call["name"], call.get("args", {})
    print(f"  tool> {name} {args.get('path')!r}")
    try:
        if name not in FUNCTIONS:
            raise ValueError(f"There is no tool named {name}.")
        result = {"result": FUNCTIONS[name](**args)}
    except (OSError, ValueError, TypeError) as error:  # the model reads the error and can try again
        print(f"  refused or failed> {error}")
        result = {"error": str(error)}
    response = {"name": name, "response": result}
    if "id" in call:
        response["id"] = call["id"]
    return {"functionResponse": response}
