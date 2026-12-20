"""The dispositions file (ADR-0030, ADR-0032): what a Ticket review left, as the closure reads it.

Every review run writes one at its tip, `.gate-runner/dispositions.json`:
each Finding and script-fed hit the review leaves, with its Disposition and
who judged, or open. The review builds it (`review/disposed.py`); the closure
Gate and the closure job only read it, so they share this module, as every
reader of the Suppression list shares `suppression_list.py`. The review's
comment in CI carries the same file on one hidden line, which a rerun
restores it from.
"""

import json
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.schemas import Definition, findings

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

DISPOSITIONS = f"{RUNNER_FOLDER}/dispositions.json"
SCHEMA = Definition("dispositions.schema.json", "dispositions")
FIXED, SUPPRESSED, STOP = "fixed", "suppressed", "stop"
LINE_OPEN = "<!-- gate-runner dispositions "
LINE_CLOSE = " -->"


class DispositionsError(Exception):
    """A dispositions file is not one: the message names the file and what misfits."""


@dataclass(frozen=True)
class Disposed:
    """One Finding or script-fed hit as the review leaves it: its Disposition, or open.

    `subject` names it, a Finding by its Failure identity, a candidate by its
    number and hit; `row` and `file` are empty for a Finding fixed since, which
    only its identity names. `disposition` and `judge` are None while it is open.
    """

    subject: str
    row: str
    file: str
    disposition: str | None = None
    judge: str | None = None

    @property
    def open(self) -> bool:
        """Whether it still awaits a Disposition."""
        return self.disposition is None


@dataclass(frozen=True)
class Dispositions:
    """The dispositions file: the review's range, and every entry it leaves, in order."""

    base: str
    tip: str
    entries: tuple[Disposed, ...]

    @property
    def open(self) -> tuple[Disposed, ...]:
        """Return each entry that still awaits a Disposition."""
        return tuple(entry for entry in self.entries if entry.open)


def table_lines(
    entries: Sequence[Disposed], rules: Mapping[str, tuple[str, ...]] | None = None
) -> list[str]:
    """Return the entries as a Markdown table, each subject quoted, open ones marked open.

    With `rules`, what each file is set against (`entry.rules_by_file`), each
    entry is set against what its file is, `on no Rule` where it is nothing.
    """
    if not entries:
        return ["No Finding or script-fed hit is left to dispose.", ""]
    head = ["| Finding or hit | Disposition | Judged by |", "|---|---|---|"]
    if rules is not None:
        head = [
            "| Finding or hit | Rules, by its file | Disposition | Judged by |",
            "|---|---|---|---|",
        ]
    return [*head, *(_table_row(entry, rules) for entry in entries), ""]


def _table_row(entry: Disposed, rules: Mapping[str, tuple[str, ...]] | None) -> str:
    against = "" if rules is None else f" {_rules_of(entry, rules)} |"
    return (
        f"| `{entry.subject}` |{against} {entry.disposition or '**open**'} | {entry.judge or ''} |"
    )


def _rules_of(entry: Disposed, rules: Mapping[str, tuple[str, ...]]) -> str:
    """Return the Rules homed in the entry's file; a dash for one fixed since, which has none."""
    if not entry.file:
        return "\N{EM DASH}"
    return "; ".join(rules.get(entry.file, ())) or "on no Rule"


def dispositions_text(dispositions: Dispositions) -> str:
    """Return the dispositions file: its JSON, keys sorted, LF, the same bytes every time."""
    return json.dumps(_document(dispositions), indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def dispositions_line(dispositions: Dispositions) -> str:
    """Return the hidden line that carries the dispositions in the review's comment.

    Every `>` is escaped, so no subject can close the HTML comment early.
    """
    document = json.dumps(_document(dispositions), sort_keys=True, ensure_ascii=False)
    return f"{LINE_OPEN}{document.replace('>', '\\u003e')}{LINE_CLOSE}"


def dispositions_in(body: str) -> Dispositions | None:
    """Return the dispositions a review comment's hidden line carries; None when it has none.

    Raises:
        DispositionsError: the line is not a dispositions file's JSON.
    """
    for line in body.splitlines():
        if line.startswith(LINE_OPEN) and line.endswith(LINE_CLOSE):
            text = line[len(LINE_OPEN) : -len(LINE_CLOSE)]
            return parse_dispositions(text, "the review comment's dispositions")
    return None


def _document(dispositions: Dispositions) -> dict[str, object]:
    return {
        "kind": "dispositions",
        "base": dispositions.base,
        "tip": dispositions.tip,
        "entries": [
            {
                "subject": entry.subject,
                "row": entry.row,
                "file": entry.file,
                "disposition": entry.disposition,
                "judge": entry.judge,
            }
            for entry in dispositions.entries
        ],
    }


def parse_dispositions(text: str, source: str) -> Dispositions:
    """Return the dispositions file `text` holds, read from `source`.

    Raises:
        DispositionsError: the text is not JSON, or misfits the file's schema.
    """
    try:
        document = json.loads(text)
    except ValueError as broken:
        msg = f"{source} is not JSON: {broken}"
        raise DispositionsError(msg) from broken
    misfits = findings(document, SCHEMA, source)
    if misfits:
        raise DispositionsError(misfits[0])
    fields = cast("dict[str, Any]", document)
    entries = tuple(
        Disposed(e["subject"], e["row"], e["file"], e["disposition"], e["judge"])
        for e in cast("list[dict[str, Any]]", fields["entries"])
    )
    return Dispositions(fields["base"], fields["tip"], entries)
