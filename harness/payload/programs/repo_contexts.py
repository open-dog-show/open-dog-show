"""The shell that reads the repo's other Context models beside one context's home.

The other Context models are every `context-model/context.yml` git tracks in
the repo the context's home is in, wherever the layout puts it, except one
inside the Payload: the Payload's reference model never lands in a target's
tree (ADR-0029), so it is none of a repo's contexts even in a repo that tracks
the Payload. Outside a repository there are none.
Each is read in draft mode, since another context mid-storm still has its
names, and summarised by `other_context.summary`.
`read_other_contexts` reads them from the work tree; `read_other_contexts_at`
reads them as a revision holds them, such as main, where the HAR-TR-CHECK Gate
reads the upstream a Translation consumes from (ADR-0043).
`context_homes` finds each tracked context's home by its name, where the
frontier reads a Slice's file. `read_advisory_at` reads every Context
model's `advisory` entries at a revision, its own context's included, where
the Spec projection selects a Spec's Out of scope by its name (ADR-0035);
`document_at` reads one YAML document as a revision holds it.
"""

from typing import TYPE_CHECKING

import yaml

from payload.programs import git
from payload.programs.context_constraints.other_context import summary
from payload.programs.context_model import (
    CONTEXT_FILE,
    DIRECTORY,
    ContextModel,
    ContextModelDocuments,
    ScopedAdvisory,
    parse_context_model,
)
from payload.programs.files import PAYLOAD, ModelFileError, parse_yaml, read_yaml
from payload.programs.schemas import Mode, ModelInvalidError

if TYPE_CHECKING:
    from pathlib import Path

    from payload.programs.context_constraints.other_context import OtherContext

PATTERN = f"**/{DIRECTORY}/{CONTEXT_FILE}"


def context_homes(root: Path) -> dict[str, str]:
    """Return the home of every Context model git tracks at `root`, by its context's name.

    A home is relative to `root`, which is the empty string for the root itself.

    Raises:
        ModelFileError: a Context model does not load; names its file.
    """
    homes: dict[str, str] = {}
    for path in _tracked(root):
        model = _draft(read_yaml(root / path), root / path)
        homes[model.name] = path.removesuffix(f"{DIRECTORY}/{CONTEXT_FILE}").rstrip("/")
    return homes


def read_other_contexts(home: Path) -> tuple[OtherContext, ...]:
    """Return every other Context model tracked in the repo the context's home is in.

    Raises:
        ModelFileError: another Context model does not load; names its file.
    """
    root = git.toplevel(home)
    if root is None:
        return ()
    own = (home / DIRECTORY / CONTEXT_FILE).resolve()
    files = (root / path for path in _tracked(root))
    return tuple(_other(read_yaml(file), file) for file in files if file.resolve() != own)


def read_other_contexts_at(home: Path, revision: str) -> tuple[OtherContext, ...]:
    """Return every other Context model `revision` tracks in the repo the context's home is in.

    Raises:
        ModelFileError: another Context model at the revision does not load; names its file.
    """
    root = git.toplevel(home)
    if root is None:
        return ()
    own = (home / DIRECTORY / CONTEXT_FILE).resolve().relative_to(root.resolve()).as_posix()
    paths = (path for path in _tracked_at(root, revision) if path != own)
    return tuple(_other(document_at(root, revision, path), root / path) for path in paths)


def read_advisory_at(home: Path, revision: str) -> tuple[ScopedAdvisory, ...]:
    """Return every `advisory` entry of every Context model `revision` tracks, with its context.

    Raises:
        ModelFileError: a `context.yml` at the revision is not YAML, or misfits its schema.
    """
    root = git.toplevel(home) or home
    found: list[ScopedAdvisory] = []
    for path in _tracked_at(root, revision):
        model = _draft(document_at(root, revision, path), root / path)
        found += [ScopedAdvisory(model.name, advisory) for advisory in model.advisory]
    return tuple(found)


def document_at(root: Path, revision: str, path: str) -> object:
    """Return the YAML document `path`, relative to `root`, holds at `revision`.

    Raises:
        ModelFileError: the file at the revision is not YAML.
    """
    text = git.show(root, revision, path).decode("utf-8")
    try:
        return parse_yaml(text)
    except yaml.YAMLError as broken:
        msg = f"{path} at {revision}: not YAML: {broken}"
        raise ModelFileError(msg, root / path) from broken


def _tracked(root: Path) -> tuple[str, ...]:
    """Return every `context.yml` of a Context model tracked at `root`, outside the Payload."""
    return tuple(path for path in git.tracked(root, PATTERN) if not _in_payload(root, path))


def _tracked_at(root: Path, revision: str) -> tuple[str, ...]:
    """Return every `context.yml` of a Context model `revision` tracks, outside the Payload."""
    paths = git.tracked_at(root, revision, PATTERN)
    return tuple(path for path in paths if not _in_payload(root, path))


def _in_payload(root: Path, path: str) -> bool:
    return (root / path).resolve().is_relative_to(PAYLOAD.resolve())


def _other(document: object, file: Path) -> OtherContext:
    return summary(_draft(document, file))


def _draft(document: object, file: Path) -> ContextModel:
    """Return a Context model's `context.yml` read in draft mode, or raise naming its file."""
    try:
        return parse_context_model(ContextModelDocuments(document, {}), Mode.DRAFT)
    except ModelInvalidError as error:
        msg = f"{file}: another Context model of the repo does not fit its schema: {error}"
        raise ModelFileError(msg, file) from error
