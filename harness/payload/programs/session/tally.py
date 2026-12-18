"""The Session tally (ADR-0034, ADR-0036, ADR-0047): one session's transcript read into its record.

Claude Code saves a session's totals to its transcript on a normal exit, the
`cost-state` line, and restores them when the session resumes, so the last
one of the session is the tally: input, output, cache-read and cache-creation
tokens summed over every model its `modelUsage` names, the subagents' and the
runtime's background calls among them, so `subagents` reads `included`.
Where no totals were saved, or the last names no model, the main loop's answers are summed once per
message id, which is all a per-message sum recovers: input and cache tokens.
Output stays `unknown`, since a step's own output count is a placeholder, and
so do the subagents, whose calls are not in the main loop. A count no source
holds is `unknown`, never zero. The transcript's format is internal to Claude
Code, so a line that is no JSON object is skipped and a figure of the wrong
shape is `unknown`: the tally is a best-effort capture, never a failure.

The record names the ticket the branch name leads with, `<kind>/<n>-<words>`
as a storm branch does, or `<n>-<words>` as a v1 target's branches do, and
the session's models: how many main-loop answers
each model gave, in the order they first answered, `model` being the first,
so the dashboard can weigh how far off its assignment a session ran. A session
the launcher opened carries its key and the model it was started on, and is
off its assignment when any main-loop answer came from another model, a
substituted model or a `/model` switch alike. It is marked, never refused.
"""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from payload.programs.scoreboard import Kind, Record

if TYPE_CHECKING:
    from collections.abc import Sequence

UNKNOWN: Literal["unknown"] = "unknown"
INCLUDED: Literal["included"] = "included"
TOTALS = "cost-state"
ANSWER = "assistant"
# The runtime's stand-in for an answer no model gave, such as an API error.
SYNTHETIC = "<synthetic>"
# `<kind>/<n>-<words>`, or a v1 branch's `<n>-<words>` with no kind (ADR-0034's capture on v1).
BRANCH_TICKET = re.compile(r"(?:[^/]+/)?(?P<ticket>[1-9]\d*)-.+")
# Each count's key in the saved totals and in a main-loop answer's usage.
TOTAL_KEYS = {
    "input": "inputTokens",
    "output": "outputTokens",
    "cache_read": "cacheReadInputTokens",
    "cache_creation": "cacheCreationInputTokens",
}
USAGE_KEYS = {
    "input": "input_tokens",
    "cache_read": "cache_read_input_tokens",
    "cache_creation": "cache_creation_input_tokens",
}

type Entry = Mapping[str, object]
type Count = int | Literal["unknown"]


@dataclass(frozen=True)
class Tokens:
    """A session's token counts, each `unknown` where no source holds it.

    `subagents` is `included` where the counts already cover the subagents' calls.
    """

    input: Count
    output: Count
    cache_read: Count
    cache_creation: Count
    subagents: Count | Literal["included"]


@dataclass(frozen=True)
class Launched:
    """The launcher's assignment, as the session's environment carries it: key and model."""

    key: str
    model: str


@dataclass(frozen=True)
class Ending:
    """What is known of a session as it ends: its id, its branch, and how it was launched.

    `branch` is None off any branch, `launched` None for a session the launcher did not open.
    """

    session: str
    branch: str | None
    launched: Launched | None


def entries(transcript: str) -> tuple[Entry, ...]:
    """Return the transcript's entries, one per line that is a JSON object."""
    found: list[Entry] = []
    for line in transcript.splitlines():
        try:
            entry = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(entry, dict):
            found.append(entry)
    return tuple(found)


def tokens(transcript: Sequence[Entry], session: str) -> Tokens:
    """Return the session's tokens: its last saved totals, else the main loop's partial sum."""
    saved = [
        entry
        for entry in transcript
        if entry.get("type") == TOTALS and entry.get("sessionId") == session
    ]
    usage = saved[-1].get("modelUsage") if saved else None
    if isinstance(usage, Mapping) and usage:
        return _totals(usage)
    return _main_loop_sum(transcript)


def answering_models(transcript: Sequence[Entry]) -> dict[str, int]:
    """Return how many main-loop answers each model gave, in the order the models first answered."""
    models: dict[str, int] = {}
    for message in _main_loop(transcript).values():
        model = message.get("model")
        if isinstance(model, str) and model != SYNTHETIC:
            models[model] = models.get(model, 0) + 1
    return models


def ticket_of(branch: str | None) -> int | None:
    """Return the ticket a branch name leads with, `[<kind>/]<n>-<words>`; None for none."""
    matched = BRANCH_TICKET.fullmatch(branch or "")
    return int(matched["ticket"]) if matched else None


def session_record(ending: Ending, transcript: str) -> Record:
    """Return the Session record of the ended session, keyed by its id."""
    read = entries(transcript)
    counted = tokens(read, ending.session)
    models = answering_models(read)
    launched = ending.launched
    return Record(
        Kind.SESSION,
        ending.session,
        {
            "session": ending.session,
            "ticket": ticket_of(ending.branch),
            "assignment": launched.key if launched else None,
            "assigned_model": launched.model if launched else None,
            "model": next(iter(models), UNKNOWN),
            "models": models,
            "off_assignment": _off_assignment(launched, models),
            "input": counted.input,
            "output": counted.output,
            "cache_read": counted.cache_read,
            "cache_creation": counted.cache_creation,
            "subagents": counted.subagents,
        },
    )


def _off_assignment(launched: Launched | None, models: Mapping[str, int]) -> bool | None:
    if launched is None or not models:
        return None
    return any(model != launched.model for model in models)


def _totals(usage: Mapping[object, object]) -> Tokens:
    per_model = [figures for figures in usage.values() if isinstance(figures, Mapping)]
    summed = {
        field: _sum([figures.get(key) for figures in per_model])
        for field, key in TOTAL_KEYS.items()
    }
    return Tokens(
        input=summed["input"],
        output=summed["output"],
        cache_read=summed["cache_read"],
        cache_creation=summed["cache_creation"],
        subagents=INCLUDED,
    )


def _main_loop_sum(transcript: Sequence[Entry]) -> Tokens:
    usages = [message.get("usage") for message in _main_loop(transcript).values()]
    per_message = [usage for usage in usages if isinstance(usage, Mapping)]
    summed = {
        field: _sum([usage.get(key) for usage in per_message]) for field, key in USAGE_KEYS.items()
    }
    return Tokens(
        input=summed["input"],
        output=UNKNOWN,
        cache_read=summed["cache_read"],
        cache_creation=summed["cache_creation"],
        subagents=UNKNOWN,
    )


def _main_loop(transcript: Sequence[Entry]) -> dict[str, Mapping[object, object]]:
    """Return each main-loop answer's message once, by its id, in the order they came."""
    messages: dict[str, Mapping[object, object]] = {}
    for entry in transcript:
        message = entry.get("message")
        if entry.get("type") != ANSWER or entry.get("isSidechain") is not False:
            continue
        if isinstance(message, Mapping) and isinstance(message.get("id"), str):
            messages.setdefault(str(message["id"]), message)
    return messages


def _sum(figures: Sequence[object]) -> Count:
    """Return the figures' sum; `unknown` for none, or for one that is no count."""
    if not figures or not all(_is_count(figure) for figure in figures):
        return UNKNOWN
    return sum(figure for figure in figures if isinstance(figure, int))


def _is_count(figure: object) -> bool:
    return isinstance(figure, int) and not isinstance(figure, bool) and figure >= 0
