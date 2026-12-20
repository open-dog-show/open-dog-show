"""Duplicated Code's subtler form (ADR-0030, ADR-0031, CC-G05): a block written again, renamed.

Identical clumps are the clone Gate's (HAR-GATE-CLONE); what is "similar,
but not quite identical" is the rule-compliance class's. The candidate is
each clone that pairs only once names and literals are read as their kind
(`typescript/clones.py`), at the clone Gate's threshold, whose sides read
differently, and one of whose sides the change writes: the hit is on that
side, naming the other.
"""

from typing import TYPE_CHECKING

from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import read_hunk
from payload.programs.typescript.clones import find_renamed_clones, load_threshold

if TYPE_CHECKING:
    from payload.programs.candidates.changed import ChangedFile, Changes
    from payload.programs.gates.hit import Hit
    from payload.programs.typescript.clones import Clone, Side, Threshold

ROW = "CC-G05"
RENAMED_CLONE = Rule(ROW, "renamed-clone", ROW)


def judge(changes: Changes) -> list[Hit]:
    """Return `judge_at`'s candidates at the Payload's clone threshold."""
    return judge_at(changes, load_threshold())


def judge_at(changes: Changes, threshold: Threshold) -> list[Hit]:
    """Return a candidate per renamed, not identical, clone one of whose sides the change writes."""
    texts = {source.path: source.text for source in changes.sources}
    touched = {file.path: file for file in changes.files}
    hits: list[Hit] = []
    for clone in find_renamed_clones(changes.sources, threshold, ()):
        one, other = _text(texts, clone.first), _text(texts, clone.second)
        if one.split() == other.split():
            continue
        hit = _hit(clone, touched)
        if hit is not None:
            hits.append(hit)
    return hits


def _text(texts: dict[str, str], side: Side) -> str:
    return read_hunk(texts[side.path], side.span)


def _hit(clone: Clone, touched: dict[str, ChangedFile]) -> Hit | None:
    """Return the hit on the side the change writes, naming the other side; None if neither."""
    for side, other in ((clone.second, clone.first), (clone.first, clone.second)):
        file = touched.get(side.path)
        if file is not None and file.touches(side.span):
            reason = f"reads like {other} with its names or literals changed: one logic, twice?"
            return RENAMED_CLONE.hit(side.path, reason, read_hunk(file.text, side.span))
    return None
