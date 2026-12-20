"""What a headless call answered (ADR-0047): `claude -p`'s result document, read into a type.

The result names every model the run used in `modelUsage`, keyed by full model
ID. The runtime's own background calls are among them: a run on
claude-sonnet-5, recorded on Claude Code 2.1.292, also lists
claude-haiku-4-5-20251001, and so does a call refused for its model. So a
call with no error was answered by the assigned model when `modelUsage` names
it; when it does not, another model answered, and the step halts. The
answering one is the other model that read the most, since the run's main
loop reads the whole system prompt and a background call a short one: in that
recording claude-sonnet-5 read 51,272 tokens and wrote 4, and the Haiku beside
it read 899 and wrote 11. A call refused for its model, not found (404) or not
allowed (403), halts the step too. An overload, a rate limit or a server error
is transient, retried on the same model; any other error fails the step.
"""

import json
from dataclasses import dataclass
from enum import StrEnum
from typing import Any

from payload.programs.headless.claude import HeadlessError

TRANSIENT = frozenset({408, 429, 500, 502, 503, 504, 529})
REFUSED = frozenset({403, 404})
READ = ("inputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")


@dataclass(frozen=True)
class ModelTokens:
    """One model the run used, by full model ID, and the tokens it read, cached or not."""

    model: str
    read_tokens: int


@dataclass(frozen=True)
class Result:
    """A call's result: its text, whether it is an error and its API status, the models it used.

    `models` is sorted by model ID.
    """

    text: str
    is_error: bool
    status: int | None
    models: tuple[ModelTokens, ...]

    def used(self, model: str) -> bool:
        """Whether `modelUsage` names `model`."""
        return any(used.model == model for used in self.models)


class Outcome(StrEnum):
    """What a call's result means for its step."""

    ANSWERED = "answered"
    OTHER_MODEL = "another model answered"
    REFUSED = "refused"
    TRANSIENT = "transient"
    FAILED = "failed"


def read_result(document: bytes) -> Result:
    """Return the result document read into a Result, or raise naming what is wrong with it."""
    try:
        found: dict[str, Any] = json.loads(document.decode("utf-8"))
        usage: dict[str, dict[str, Any]] = found["modelUsage"]
        return Result(
            str(found["result"]),
            bool(found["is_error"]),
            _status(found.get("api_error_status")),
            tuple(
                ModelTokens(model, sum(int(tokens[kind]) for kind in READ))
                for model, tokens in sorted(usage.items())
            ),
        )
    except (ValueError, KeyError, TypeError, AttributeError) as broken:
        msg = f"a headless result the runner cannot read: {broken!r} in {document[:200]!r}"
        raise HeadlessError(msg) from broken


def _status(found: object) -> int | None:
    """Return the API status a result names, None when it names none, or refuse another value."""
    if found is None or (isinstance(found, int) and not isinstance(found, bool)):
        return found
    msg = f"api_error_status is {found!r}, not a status code"
    raise TypeError(msg)


def outcome(result: Result, model: str) -> Outcome:
    """Return what the result means for a step asked of `model`.

    An error is judged by its status alone, since a failed call may list only a
    background model: a refusal, a transient error, or any other failure. A
    result with no error that never names `model` was answered by another.
    """
    if result.is_error:
        if result.status in REFUSED:
            return Outcome.REFUSED
        return Outcome.TRANSIENT if result.status in TRANSIENT else Outcome.FAILED
    return Outcome.ANSWERED if result.used(model) else Outcome.OTHER_MODEL


def answering(result: Result, model: str) -> str | None:
    """Return the model that answered in `model`'s place: the other that read most, or None."""
    others = [used for used in result.models if used.model != model]
    if not others:
        return None
    return max(others, key=lambda used: (used.read_tokens, used.model)).model
