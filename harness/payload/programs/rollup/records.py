"""The records the nightly roll-up reads (ADR-0034), each parsed once from its file into a type.

The roll-up reads four kinds: Ticket records, v2's and v1's, Session records,
Touchpoint events and Escape records; an Install record is left out of every
roll-up, and the other kinds carry no number the dashboard shows yet. Only
the columns the roll-up reads are parsed, so a record written before a later
column existed still reads, and a moment is parsed once into a `datetime`.
A file that is not JSON, or a record whose read column is of the wrong shape,
a stamp that is no UTC moment among them, raises RecordError naming the file
and the column; the roll-up lists it as unread rather than stopping on it.
"""

import json
import re
from dataclasses import dataclass
from datetime import datetime
from typing import TYPE_CHECKING, TypeGuard

from payload.programs.scoreboard import UNKNOWN, V1, Kind

if TYPE_CHECKING:
    from collections.abc import Mapping

# A moment as the tracker or git stamps it, in UTC, as the stamp schema's `at` holds it.
STAMP = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
TOKEN_FIELDS = ("input", "output", "cache_read", "cache_creation")


class RecordError(Exception):
    """A record the roll-up cannot read; the message names its file and the column."""


@dataclass(frozen=True)
class TicketRow:
    """A Ticket record: whose harness, the tickets it bears on, when it merged, its counts.

    `harness` is `v1` or the Payload version that wrote it, `models` the
    distinct models of its steps, sorted, none for v1; `merged_at` is None
    for a ticket not merged. A count the record does not carry is None: a v1
    record carries no Claim, a v2 record no wall-clock nor red run count;
    `said` is a v1 pull request's reviews and comments by a person.
    """

    key: str
    harness: str
    tickets: tuple[int, ...]
    merged_at: datetime | None
    models: tuple[str, ...] = ()
    claims: int | None = None
    failing_claims: int | None = None
    gate_hits: int | None = None
    wall_clock: int | None = None
    red_runs: int | None = None
    said: int | None = None


@dataclass(frozen=True)
class SessionRow:
    """A Session record: the ticket its branch derived, its tokens; None where any is unknown."""

    ticket: int | None
    tokens: int | None


@dataclass(frozen=True)
class TouchpointRow:
    """A Touchpoint event: the tickets it bears on, when, and since when it waited on the human."""

    tickets: tuple[int, ...]
    at: datetime
    waiting_since: datetime | None


@dataclass(frozen=True)
class EscapeRow:
    """An Escape record: the merged ticket it is attributed to."""

    ticket: int


@dataclass(frozen=True)
class Records:
    """Every record the roll-up reads, by kind, and why each unreadable file was not read."""

    tickets: tuple[TicketRow, ...] = ()
    sessions: tuple[SessionRow, ...] = ()
    touchpoints: tuple[TouchpointRow, ...] = ()
    escapes: tuple[EscapeRow, ...] = ()
    unread: tuple[str, ...] = ()


def read_records(files: Mapping[str, bytes]) -> Records:
    """Return the records the branch's files hold, by path; each unreadable one listed as unread."""
    tickets: list[TicketRow] = []
    sessions: list[SessionRow] = []
    touchpoints: list[TouchpointRow] = []
    escapes: list[EscapeRow] = []
    unread: list[str] = []
    for path in sorted(files):
        kind = path.split("/", 1)[0]
        try:
            if kind == Kind.TICKET:
                tickets.append(ticket_row(_document(path, files[path]), path))
            elif kind == Kind.SESSION:
                sessions.append(session_row(_document(path, files[path]), path))
            elif kind == Kind.TOUCHPOINT:
                touchpoints.append(touchpoint_row(_document(path, files[path]), path))
            elif kind == Kind.ESCAPE:
                escapes.append(escape_row(_document(path, files[path]), path))
        except RecordError as error:
            unread.append(str(error))
    return Records(
        tuple(tickets), tuple(sessions), tuple(touchpoints), tuple(escapes), tuple(unread)
    )


def ticket_row(document: Mapping[str, object], path: str) -> TicketRow:
    """Return the Ticket record's row, v1's or v2's by its `harness` tag."""
    key = path.removeprefix(f"{Kind.TICKET.value}/").removesuffix(".json")
    if document.get("harness") == V1:
        return TicketRow(
            key,
            V1,
            _tickets(document, "tickets", path),
            _stamp(document, "merged_at", path),
            wall_clock=_count(document, "wall_clock", path),
            red_runs=_count(document, "red_runs", path),
            said=_count(document, "reviews", path) + _count(document, "comments", path),
        )
    return TicketRow(
        key,
        _text(document, "payload_version", path),
        (_count(document, "ticket", path),),
        _stamp(document, "merged_at", path) if "merged_at" in document else None,
        _models(document, path),
        _count(document, "claims", path),
        _count(document, "failing_claims", path),
        _gate_hits(document, path),
    )


def session_row(document: Mapping[str, object], path: str) -> SessionRow:
    """Return the Session record's row: its tokens summed, None where any figure is unknown."""
    ticket = document.get("ticket")
    if ticket is not None and not _is_count(ticket):
        msg = f"{path}: ticket is {ticket!r}, not a ticket"
        raise RecordError(msg)
    figures = [document.get(name) for name in TOKEN_FIELDS]
    known = [figure for figure in figures if _is_count(figure)]
    if len(known) + figures.count(UNKNOWN) != len(figures):
        msg = f"{path}: its tokens are neither counts nor {UNKNOWN}: {figures!r}"
        raise RecordError(msg)
    return SessionRow(ticket, sum(known) if len(known) == len(figures) else None)


def touchpoint_row(document: Mapping[str, object], path: str) -> TouchpointRow:
    """Return the Touchpoint event's row."""
    since = _stamp(document, "waiting_since", path) if document.get("waiting_since") else None
    return TouchpointRow(_tickets(document, "tickets", path), _stamp(document, "at", path), since)


def escape_row(document: Mapping[str, object], path: str) -> EscapeRow:
    """Return the Escape record's row."""
    return EscapeRow(_count(document, "ticket", path))


def _document(path: str, content: bytes) -> dict[str, object]:
    try:
        document = json.loads(content.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as broken:
        msg = f"{path}: not JSON ({broken})"
        raise RecordError(msg) from broken
    if not isinstance(document, dict):
        msg = f"{path}: not a record but {type(document).__name__}"
        raise RecordError(msg)
    return document


def _is_count(value: object) -> TypeGuard[int]:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _count(document: Mapping[str, object], column: str, path: str) -> int:
    value = document.get(column)
    if not _is_count(value):
        msg = f"{path}: {column} is {value!r}, not a count"
        raise RecordError(msg)
    return value


def _text(document: Mapping[str, object], column: str, path: str) -> str:
    value = document.get(column)
    if not isinstance(value, str) or not value:
        msg = f"{path}: {column} is {value!r}, not text"
        raise RecordError(msg)
    return value


def _stamp(document: Mapping[str, object], column: str, path: str) -> datetime:
    value = document.get(column)
    if not isinstance(value, str) or not STAMP.fullmatch(value):
        msg = f"{path}: {column} is {value!r}, not a UTC moment"
        raise RecordError(msg)
    return datetime.fromisoformat(value)


def _tickets(document: Mapping[str, object], column: str, path: str) -> tuple[int, ...]:
    value = document.get(column)
    if not isinstance(value, list) or not all(_is_count(item) for item in value):
        msg = f"{path}: {column} is {value!r}, not a list of tickets"
        raise RecordError(msg)
    return tuple(sorted(value))


def _models(document: Mapping[str, object], path: str) -> tuple[str, ...]:
    value = document.get("models")
    models = list(value.values()) if isinstance(value, dict) else None
    if models is None or not all(m is None or isinstance(m, str) for m in models):
        msg = f"{path}: models is {value!r}, not a mapping of steps to a model or null"
        raise RecordError(msg)
    return tuple(sorted({model for model in models if isinstance(model, str)}))


def _gate_hits(document: Mapping[str, object], path: str) -> int:
    value = document.get("gate_hits")
    hits = value if isinstance(value, list) else None
    failures = [hit.get("failures") if isinstance(hit, dict) else None for hit in hits or ()]
    if hits is None or not all(_is_count(figure) for figure in failures):
        msg = f"{path}: gate_hits is {value!r}, not a list of hits"
        raise RecordError(msg)
    return sum(figure for figure in failures if _is_count(figure))
