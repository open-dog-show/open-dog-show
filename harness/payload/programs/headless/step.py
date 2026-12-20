"""One headless step on its model (ADR-0047): asked, checked on `modelUsage`, halted on another.

The step asks its model through the port and reads what answered. The model
it was assigned answers, or the step halts with `ModelUnavailableError`
naming the model asked and the one that answered, if any: refused, or
answered by another model. It is never retried on another model, which would
run an unmeasured model under the Payload version's name. A transient
failure is retried on the same model, `ATTEMPTS` times in all; any other
error fails the step.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.headless.claude import TimedOutError
from payload.programs.headless.result import Outcome, answering, outcome, read_result

if TYPE_CHECKING:
    from payload.programs.headless.claude import Headless
    from payload.programs.headless.result import Result

ATTEMPTS = 3


class ModelUnavailableError(Exception):
    """The step's model refused the call or another answered; it names both, the second if any."""

    def __init__(self, requested: str, answering: str | None) -> None:
        """Hold the model asked and the one that answered, None when none did."""
        answered = f"{answering} answered" if answering else "no model answered"
        super().__init__(f"asked for {requested}; {answered}")
        self.requested = requested
        self.answering = answering


class StepFailedError(Exception):
    """The step failed for another reason than its model; the message names the model and why."""


@dataclass(frozen=True)
class Answer:
    """What the step's model answered: that model, the one asked, and the text of its answer."""

    model: str
    text: str


def ask(headless: Headless, model: str, prompt: str) -> Answer:
    """Ask `model` the prompt through `headless`; return its answer, or halt the step."""
    failures: list[str] = []
    for _attempt in range(ATTEMPTS):
        try:
            result = read_result(headless.ask(model, prompt))
        except TimedOutError as timed_out:
            failures.append(str(timed_out))
            continue
        found = outcome(result, model)
        if found is not Outcome.TRANSIENT:
            return _settled(found, result, model)
        failures.append(f"{result.status}: {result.text}")
    msg = f"{model} failed {ATTEMPTS} times on a transient error: {'; '.join(failures)}"
    raise StepFailedError(msg)


def _settled(found: Outcome, result: Result, model: str) -> Answer:
    """Return the answer of a call that settled, or raise the halt or the failure it is."""
    if found is Outcome.ANSWERED:
        return Answer(model, result.text)
    if found is Outcome.REFUSED:
        raise ModelUnavailableError(model, None)
    if found is Outcome.OTHER_MODEL:
        raise ModelUnavailableError(model, answering(result, model))
    msg = f"{model} answered with an error: {result.text}"
    raise StepFailedError(msg)
