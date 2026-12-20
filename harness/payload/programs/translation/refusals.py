"""How the Translation stops short of a Code model: four refusals, each naming what and why.

A Slice returned to its Storm is ADR-0027's stop: the Context model holds
something no option of a Hole can repair, such as a Scenario that contradicts
the stated lifecycle (ADR-0053), and the reopened storm records the question.
An upstream refusal is ADR-0043's: a consumed event the upstream Context model
does not produce. A construct not derived is one the Code model cannot hold yet,
and an invalid choice is a ledger entry whose choice its Hole cannot take.
"""


class TranslationError(Exception):
    """The Translation cannot produce a Code model; the message names the element and why."""


class SliceReturnedError(TranslationError):
    """A Slice goes back to its Storm with the question its Context model leaves open."""

    def __init__(self, slice_: str, question: str) -> None:
        """Name the returned Slice and the question the reopened storm decides."""
        super().__init__(f"Slice {slice_!r} returns to its Storm: {question}")
        self.slice = slice_
        self.question = question


class UpstreamMissingError(TranslationError):
    """A consumed event the upstream Context model in the repo does not produce as consumed."""


class NotDerivedError(TranslationError):
    """A construct of the Context model, or a choice, the Code model cannot hold yet."""


class ChoiceInvalidError(TranslationError):
    """A ledger choice that does not fit its Hole, such as attributes the Scenarios do not show."""
