"""The human-readable copy of a Context model, in Gherkin's vocabulary and Markdown (ADR-0026).

It borrows Gherkin's words and not its grammar: each Slice with its stories,
each Rule as a `Rule:` heading with
its category and its statement under it (an invariant Rule's sentence copied
from its aggregate, after the invariant's name), a Guarantor as a line under
its Rule, and each Scenario with Given, When and Then lines and its data as
tables, a missing Given or When leaving out its line and a missing Then
marked `(not written yet)`. A value with attributes is spelled
in its one cell, each attribute by name: `row A, number 1`. No `.feature` file is written and
nothing parses this text.

The wording of a Scenario's lines, a Rule's statement and a Hot spot's
sentence is decided here once, as steps of words and tables, so that every
view of the model, its text rendering, the Spec and the board viewer's page,
reads the same.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.context_model import (
    ClockReads,
    CommandWhen,
    GivenEvent,
    Inputs,
    Issued,
    NextIds,
    Recorded,
    Rejected,
    Result,
    Rows,
    RuleCategory,
    ServiceWhen,
)

if TYPE_CHECKING:
    from collections.abc import Iterable, Sequence

    from payload.programs.context_model import (
        ContextModel,
        Data,
        Datum,
        Given,
        HotSpot,
        Issuer,
        Rule,
        Scenario,
        Slice,
        Then,
        When,
    )

NOT_WRITTEN = "(not written yet)"


@dataclass(frozen=True)
class Code:
    """A value a line spells as code, such as an id or an instant."""

    text: str


type Word = str | Code
"""One run of a line: plain text, or a value spelled as code."""


@dataclass(frozen=True)
class Table:
    """A step's data: its columns in first-seen order and each row's cells, every value spelled."""

    columns: tuple[str, ...]
    rows: tuple[tuple[str, ...], ...]


@dataclass(frozen=True)
class Step:
    """One Given, When or Then line: its keyword (`And` after the first), its words, its data."""

    keyword: str
    words: tuple[Word, ...]
    table: Table | None = None


@dataclass(frozen=True)
class Statement:
    """A Rule's statement; for an invariant Rule, its invariant's name and that sentence."""

    text: str
    invariant: str | None = None


def slice_blocks(slice_: Slice, model: ContextModel, level: int) -> list[str]:
    """Return one Slice's Markdown blocks: its heading at `level`, each Rule's one below.

    Each Scenario's heading sits one below its Rule's, so a view that nests the
    Slice deeper than the model's own rendering keeps the same shape.
    """
    blocks = [f"{_heading(level)} {slice_.name}", *slice_.stories]
    for rule in slice_.rules:
        blocks += _rule(rule, model, level + 1)
        for scenario in rule.scenarios:
            blocks += _scenario(scenario, slice_.name, level + 2)
    return blocks


def hot_spot_sentence(hot_spot: HotSpot) -> str:
    """Return what a Hot spot asks, of what, of whom and where it was raised, after its name."""
    ticket = f"; Hot spot ticket #{hot_spot.ticket}" if hot_spot.ticket is not None else ""
    boundary = "; a boundary question" if hot_spot.boundary else ""
    return (
        f"({hot_spot.kind}, about {', '.join(hot_spot.about)}): "
        f"{hot_spot.question} To be answered by {hot_spot.answer_by}. "
        f"Raised by {hot_spot.raised_by} in {hot_spot.raised.feature} "
        f"on {hot_spot.raised.date}{boundary}{ticket}."
    )


def statement(rule: Rule, model: ContextModel) -> Statement:
    """Return the Rule's statement, or for an invariant Rule its invariant's name and sentence."""
    if rule.category is not RuleCategory.INVARIANT:
        return Statement(rule.statement or NOT_WRITTEN)
    invariant = model.invariant(rule.invariant) if rule.invariant else None
    text = invariant.statement if invariant and invariant.statement else NOT_WRITTEN
    return Statement(text, rule.invariant or NOT_WRITTEN)


def guarantor_line(rule: Rule) -> str | None:
    """Return the line naming the Rule's Guarantor, or None when the Rule names none."""
    if rule.guarantor is None:
        return None
    detail = f": {rule.guarantor.detail}" if rule.guarantor.detail else ""
    return f"Guarantor: {rule.guarantor.kind}{detail}."


def scenario_steps(scenario: Scenario, slice_: str) -> tuple[Step, ...]:
    """Return a Scenario's lines in order: its Givens, its When when it has one, its Thens."""
    steps = [_given(given, _keyword("Given", index)) for index, given in enumerate(scenario.given)]
    if scenario.when is not None:
        steps.append(_when(scenario.when))
    steps += _then(scenario.then, scenario.reader, slice_)
    return tuple(steps)


def _heading(level: int) -> str:
    return "#" * level


def _rule(rule: Rule, model: ContextModel, level: int) -> list[str]:
    said = statement(rule, model)
    text = f"_{said.invariant}:_ {said.text}" if said.invariant is not None else said.text
    guarantor = guarantor_line(rule)
    heading = f"{_heading(level)} Rule: {rule.name} ({rule.category})"
    return [heading, text, *([guarantor] if guarantor else [])]


def _scenario(scenario: Scenario, slice_: str, level: int) -> list[str]:
    blocks = [f"{_heading(level)} Scenario: {scenario.title}"]
    for step in scenario_steps(scenario, slice_):
        blocks.append(f"**{step.keyword}** {_markdown_words(step.words)}")
        if step.table is not None:
            blocks.append(_markdown_table(step.table))
    return blocks


def _markdown_words(words: Iterable[Word]) -> str:
    return "".join(f"`{word.text}`" if isinstance(word, Code) else word for word in words)


def _markdown_table(table: Table) -> str:
    lines = [_row(table.columns), _row(["---"] * len(table.columns))]
    lines += [_row(row) for row in table.rows]
    return "\n".join(lines)


def _row(cells: Sequence[str]) -> str:
    return "| " + " | ".join(_cell(cell) for cell in cells) + " |"


def _cell(text: str) -> str:
    return text.replace("\\", "\\\\").replace("|", "\\|")


def _keyword(first: str, index: int) -> str:
    """Return a leg's keyword: its own word first, `And` after."""
    return first if index == 0 else "And"


def _step(keyword: str, words: tuple[Word, ...], data: Data) -> Step:
    """Return a line with its data as a one-row table, or with none when it has no data."""
    return Step(keyword, words, _table([data]) if data else None)


def _given(given: Given, keyword: str) -> Step:
    match given:
        case GivenEvent(event, data):
            return _step(keyword, (event,), data)
        case NextIds(ids):
            return Step(keyword, ("the next ids are ", *_listed(ids)))
        case ClockReads(instant):
            return Step(keyword, ("the clock reads ", Code(instant)))
        case Inputs(data):
            return _step(keyword, ("the inputs",), data)


def _when(when: When) -> Step:
    match when:
        case ServiceWhen(service):
            return Step("When", (service, " is called"))
        case CommandWhen(command, actor, data):
            issued = (*_by(actor), " issues ", command) if actor else (command, " is issued")
            return _step("When", issued, data)


def _then(then: Then | None, reader: Issuer | None, slice_: str) -> list[Step]:
    match then:
        case None:
            return [Step("Then", (NOT_WRITTEN,))]
        case Recorded(events):
            return [
                _step(_keyword("Then", index), (outcome.event,), outcome.data)
                for index, outcome in enumerate(events)
            ]
        case Rows(rows):
            return [_rows(rows, reader, slice_)]
    return [_outcome(then)]


def _rows(rows: Sequence[Data], reader: Issuer | None, slice_: str) -> Step:
    lists = (slice_, *_read_by(reader), " lists")
    if not rows:
        return Step("Then", (*lists, " nothing"))
    return Step("Then", lists, _table(rows))


def _outcome(then: Rejected | Issued | Result) -> Step:
    match then:
        case Rejected(reason, data):
            return _step("Then", ("it is refused: ", reason), data)
        case Issued(command, data):
            if command is None:
                return Step("Then", ("no command is issued",))
            return _step("Then", (command, " is issued"), data)
        case Result(data):
            return _step("Then", ("the result is",), data)


def _by(issuer: Issuer) -> tuple[Word, ...]:
    """Return the issuer by name, with its data inline and a closing comma when it has data."""
    if not issuer.data:
        return (issuer.name,)
    return (issuer.name, ", with ", *_inline(issuer.data), ",")


def _read_by(reader: Issuer | None) -> tuple[Word, ...]:
    if reader is None:
        return ()
    return (", read by ", *_by(reader), *(() if reader.data else (",",)))


def _inline(data: Data) -> tuple[Word, ...]:
    """Return each field with its value as code, the last pair after `and`."""
    pairs = [(f"{field} ", Code(_spelled(value))) for field, value in data.items()]
    return _joined(pairs, " and ")


def _listed(values: Sequence[str]) -> tuple[Word, ...]:
    """Return each value as code, parted by commas."""
    return _joined([(Code(value),) for value in values], ", ")


def _joined(parts: Sequence[tuple[Word, ...]], last: str) -> tuple[Word, ...]:
    """Return the parts in order, parted by commas, with `last` before the final part."""
    words: list[Word] = []
    for index, part in enumerate(parts):
        if index:
            words.append(last if index == len(parts) - 1 else ", ")
        words += part
    return tuple(words)


def _spelled(value: Datum) -> str:
    """Return a value as one cell holds it: text as it is, a value's attributes each by name.

    A list is its items in order, in brackets.
    """
    if isinstance(value, str):
        return value
    if isinstance(value, Mapping):
        return ", ".join(f"{name} {_attribute(datum)}" for name, datum in value.items())
    return f"[{', '.join(_attribute(item) for item in value)}]"


def _attribute(value: Datum) -> str:
    return f"({_spelled(value)})" if isinstance(value, Mapping) else _spelled(value)


def _table(rows: Sequence[Data]) -> Table:
    columns = tuple(dict.fromkeys(field for row in rows for field in row))
    return Table(
        columns, tuple(tuple(_spelled(row.get(column, "")) for column in columns) for row in rows)
    )
