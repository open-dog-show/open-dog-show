"""The models' and the generator's door to the disk: read YAML and JSON, write LF.

The modules that decide take and return values and reach files only through
here; the Stack profile's tool runs sit behind their own module, `profile.py`.
"""

import json
from pathlib import Path

import yaml

PAYLOAD = Path(__file__).parent.parent


class _TextTimestamps(yaml.SafeLoader):
    """YAML's safe loader, but a date or a timestamp stays the text it was written as.

    A model's example data and a Hot spot's date are text by schema; YAML's
    implicit timestamp would turn an unquoted `2026-10-01` into a date object.
    """


_TextTimestamps.yaml_implicit_resolvers = {
    first: [(tag, regexp) for tag, regexp in resolvers if tag != "tag:yaml.org,2002:timestamp"]
    for first, resolvers in yaml.SafeLoader.yaml_implicit_resolvers.items()
}


class ModelFileError(Exception):
    """A model file is missing or is not YAML; the message names the file, kept as `path`."""

    def __init__(self, message: str, path: Path) -> None:
        """Hold the message and the file it is about."""
        super().__init__(message)
        self.path = path


def read_yaml(path: Path) -> object:
    """Return the parsed YAML document at `path`."""
    try:
        text = path.read_text(encoding="utf-8")
    except FileNotFoundError as missing:
        msg = f"{path}: no such model file"
        raise ModelFileError(msg, path) from missing
    try:
        return parse_yaml(text)
    except yaml.YAMLError as broken:
        msg = f"{path}: not YAML: {broken}"
        raise ModelFileError(msg, path) from broken


def parse_yaml(text: str) -> object:
    """Return the YAML document in `text`, every date and timestamp kept as text."""
    return yaml.load(text, Loader=_TextTimestamps)  # noqa: S506 - a SafeLoader subclass


def read_json(path: Path) -> object:
    """Return the parsed JSON document at `path`, such as a schema the Payload ships."""
    return json.loads(path.read_text(encoding="utf-8"))


def read_bytes(path: Path) -> bytes | None:
    """Return the bytes at `path`, or None when there is no such file."""
    try:
        return path.read_bytes()
    except FileNotFoundError:
        return None


def same_text(first: bytes, second: bytes) -> bool:
    """Whether two files hold the same bytes once CRLF line endings are read as LF (ADR-0033)."""
    return first.replace(b"\r\n", b"\n") == second.replace(b"\r\n", b"\n")


def lf(text: str) -> str:
    """Return `text` with its CRLF line endings read as LF, as a checkout or a forge may give it."""
    return text.replace("\r\n", "\n")


def yaml_text(document: object, *, width: float = 100) -> str:
    """Return `document` as YAML in its own key order, the same bytes on every run.

    A string longer than `width` is folded onto more lines; pass `math.inf` to
    keep every string on one line, where a reader greps for it whole.
    """
    return yaml.safe_dump(document, sort_keys=False, allow_unicode=True, width=width)


def write_text(path: Path, text: str) -> None:
    """Write `text` to `path` as UTF-8 with LF line endings, creating its folders."""
    write_bytes(path, text.encode("utf-8"))


def append_text(path: Path, text: str) -> None:
    """Append `text` to `path` as UTF-8 with LF line endings, creating it and its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("ab") as appended:
        appended.write(text.encode("utf-8"))


def write_bytes(path: Path, content: bytes) -> None:
    """Write `content` to `path` unchanged, creating its folders."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(content)
