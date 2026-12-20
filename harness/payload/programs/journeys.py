"""Journey scenarios (ADR-0022, ADR-0026) as typed values, one YAML file per journey in `journeys/`.

A journey crosses contexts and features and lists its steps in order; a step
has no Given, and a later step refers to a value captured from an earlier Then
as `${name}`. `read_journey_documents` is the shell; `parse_journeys` decides.
`journey_name` names the journey a Journey test executes, by the file it
shares a stem with.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

import yaml

from payload.programs.context_model import Issuer
from payload.programs.files import read_bytes, read_yaml
from payload.programs.schemas import Definition, Mode, ModelInvalidError, findings
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

SCHEMA = "journey.schema.json"
DIRECTORY = "journeys"

# One document's raw mapping, as the schema has already shaped it.
type _Doc = Mapping[str, Any]


@dataclass(frozen=True)
class CommandSent:
    """A step's When: one exposed command of one context, with its data."""

    context: str
    command: str
    actor: Issuer | None
    data: Mapping[str, str]


@dataclass(frozen=True)
class ReadModelQueried:
    """A step's When: one read model of one context queried."""

    context: str
    read_model: str
    actor: Issuer | None
    data: Mapping[str, str]


@dataclass(frozen=True)
class Published:
    """A step's Then: a published event with its data."""

    event: str
    data: Mapping[str, str]


@dataclass(frozen=True)
class Listed:
    """A step's Then: the rows a read model lists."""

    rows: tuple[Mapping[str, str], ...]


@dataclass(frozen=True)
class Step:
    """One step of a journey: its When, its Then, and what it captures for later steps."""

    when: CommandSent | ReadModelQueried
    then: Published | Listed | None
    captures: Mapping[str, str]


@dataclass(frozen=True)
class Journey:
    """One user's path: the contexts and features it crosses, and its steps in order."""

    name: str
    contexts: tuple[str, ...]
    features: tuple[str, ...]
    steps: tuple[Step, ...]


def journey_name(home: Path, test: str) -> str:
    """Return the name of the journey a Journey test executes, its test's path if none is found.

    The journey's file in `journeys/` shares the test file's stem, as the Stack profile names it.
    """
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            stem = profile.journey_stem(test)
    content = read_bytes(home / DIRECTORY / f"{stem}.yml")
    document = None if content is None else yaml.safe_load(content.decode("utf-8"))
    named = document.get("journey") if isinstance(document, dict) else None
    return f"the journey {named}" if isinstance(named, str) else test


def read_journey_documents(directory: Path) -> dict[str, object]:
    """Read every journey file under `directory`, keyed by its path below it."""
    return {
        path.relative_to(directory).as_posix(): read_yaml(path)
        for path in sorted(directory.rglob("*.yml"))
    }


def check_journeys(documents: Mapping[str, object], mode: Mode) -> tuple[str, ...]:
    """Return every place a journey file misfits the schema in `mode`, each naming its file."""
    found: tuple[str, ...] = ()
    for source in sorted(documents):
        found += findings(documents[source], Definition(SCHEMA, "journey", mode), source)
    return found


def parse_journeys(
    documents: Mapping[str, object], mode: Mode = Mode.STRICT
) -> tuple[Journey, ...]:
    """Validate every journey file in `mode` and return the journeys in file-path order.

    Raises:
        ModelInvalidError: a journey file does not fit the schema in `mode`; names its file.
    """
    found = check_journeys(documents, mode)
    if found:
        raise ModelInvalidError(found[0])
    journeys = cast("Mapping[str, _Doc]", documents)
    return tuple(_journey(journeys[source]) for source in sorted(journeys))


def _journey(document: _Doc) -> Journey:
    return Journey(
        name=document["journey"],
        contexts=tuple(document.get("contexts", ())),
        features=tuple(document.get("features", ())),
        steps=tuple(_step(s) for s in document.get("steps", ())),
    )


def _step(document: _Doc) -> Step:
    then = document.get("then")
    return Step(
        when=_when(document["when"]),
        then=_then(then) if then is not None else None,
        captures=dict(document.get("captures", {})),
    )


def _when(document: _Doc) -> CommandSent | ReadModelQueried:
    actor = document.get("actor")
    sender = Issuer(actor["name"], dict(actor.get("data", {}))) if actor is not None else None
    data = dict(document.get("data", {}))
    if "command" in document:
        return CommandSent(document["context"], document["command"], sender, data)
    return ReadModelQueried(document["context"], document["read_model"], sender, data)


def _then(document: _Doc) -> Published | Listed:
    if "event" in document:
        return Published(document["event"], dict(document.get("data", {})))
    return Listed(tuple(dict(row) for row in document["rows"]))
