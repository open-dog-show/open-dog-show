"""The ledger Gate, HAR-GATE-LEDGER (ADR-0035).

The ledger program derives each Slice's entry from the committed tree; the
Gate derives it again and fails when the committed entry is missing or differs,
line endings read as LF, or when the entry lists anything unresolved. So a hand
edit of an entry and a tree the entry no longer describes report the same way.
An invariant Rule with no home, its rejection built nowhere its decide Fill's
export reaches or no decide Fill to search, is DDD-AGG-05's, the root
checking every invariant, which this Gate carries as its home per invariant
Rule. Every other unresolved link is the Gate's own, an invariant Rule that
declares no rejection among them, the Code model's fault HAR-MODEL-ONEREJ
names.
An entry no `.gitattributes` rule forces to LF is a hit too (`line_endings.py`).

A Slice branch is held to its own Slice's links, not to those of a Slice still
to be filled (ADR-0079): a Slice a never-filled region holds, one at its
scaffold at the Diff's base and at its tip, is another ticket's unless the pull
request's Slice ticket names it (`scenario_ring.never_filled`, ADR-0074), and
an unresolved link in its entry that a Fill file's content left open is no
hit. Every other link in its entry is still one, and every entry is still held
to existing, to matching the derived one and to LF.
"""

from typing import TYPE_CHECKING

from payload.programs.files import read_bytes, same_text
from payload.programs.gates import line_endings
from payload.programs.gates.gate import PRE_PUSH_AND_GATE_JOB, Gate
from payload.programs.gates.hit import Rule
from payload.programs.gates.scenario_ring import never_filled
from payload.programs.ledger.entry import Gap
from payload.programs.ledger.program import derive_entries

if TYPE_CHECKING:
    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.generator.core import Formatter
    from payload.programs.ledger.entry import Unresolved
    from payload.programs.ledger.program import DerivedEntry

ROW = "HAR-GATE-LEDGER"
MISSING = Rule(ROW, "entry-missing", ROW)
DIFFERS = Rule(ROW, "entry-differs", ROW)
UNRESOLVED = Rule(ROW, "entry-unresolved", ROW)
UNHOMED = Rule(ROW, "invariant-unhomed", "DDD-AGG-05")
UNFORCED = line_endings.rule(ROW)
RULES = (MISSING, DIFFERS, UNRESOLVED, UNHOMED, UNFORCED)


def compare(committed: bytes | None, derived: DerivedEntry, *, held: bool = False) -> list[Hit]:
    """Return the hits on one entry: missing or different from the derived one, and unresolved.

    In the entry of a Slice `held` as another ticket's, a link a Fill file left open is no hit.
    """
    unresolved = (item for item in derived.entry.unresolved if not held or item.fill is None)
    hits = [_unresolved(derived.path, item) for item in unresolved]
    if committed is None:
        hits.insert(0, MISSING.hit(derived.path, "entry is missing; run the ledger program"))
    elif not same_text(committed, derived.content):
        hits.insert(0, DIFFERS.hit(derived.path, "differs from the derived entry; run the ledger"))
    return hits


def _unresolved(path: str, item: Unresolved) -> Hit:
    rule = UNHOMED if item.gap is Gap.NO_HOME else UNRESOLVED
    return rule.hit(path, f"unresolved: {item.text}")


def gate(*, formatter: Formatter | None = None) -> Gate:
    """Return the Gate that derives every Slice's entry at the Diff's home and compares it.

    It reads the work tree, and the Diff's base only for which regions were
    never filled. The ledger program derives each entry; `formatter` takes the
    target's pinned formatter's place.
    """

    def run(diff: Diff) -> list[Hit]:
        derived = derive_entries(diff.home, formatter)
        held = never_filled(diff)
        return [
            *line_endings.check(diff.home, UNFORCED, [entry.path for entry in derived]),
            *(
                hit
                for entry in derived
                for hit in compare(
                    read_bytes(diff.home / entry.path), entry, held=entry.entry.slice in held
                )
            ),
        ]

    return Gate(ROW, RULES, run, PRE_PUSH_AND_GATE_JOB)


GATE = gate()
