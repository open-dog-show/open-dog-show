"""The red journeys a run on main leaves for the repair-ticket step (ADR-0032, ADR-0073).

The integration program writes them to `RED_JOURNEYS` in the runner's folder
when its run on main is red; the repair-ticket step, the workflow's next step,
reads them back. A run names the push it judged, by the commit main stood at
before it and the commit it brought, and each red journey with its hits, or
the Journey set as a whole when its Gates could not judge it at all.
"""

import dataclasses
import json
from dataclasses import dataclass
from typing import Any

from payload.programs.evidence.fields import RUNNER_FOLDER
from payload.programs.gates.hit import Hit

RED_JOURNEYS = f"{RUNNER_FOLDER}/red-journeys.json"
JOURNEY_SET = "the Journey set"
HIT_FIELDS = frozenset(field.name for field in dataclasses.fields(Hit))


class RedJourneysError(Exception):
    """A red-journeys file misfits its shape; the message names what is wrong."""


@dataclass(frozen=True)
class RedJourney:
    """One journey a run on main found red: its test, its name, its hits, or why none were judged.

    `test` is the Journey test file, or `JOURNEY_SET` when a Journey Gate
    crashed and the set was judged as a whole; `crash` then says why.
    """

    test: str
    journey: str
    hits: tuple[Hit, ...] = ()
    crash: str | None = None


@dataclass(frozen=True)
class RedRun:
    """A run on main gone red: the push's commit, the commit main stood at before, the journeys."""

    pushed: str
    before: str
    journeys: tuple[RedJourney, ...]


def red_text(run: RedRun) -> str:
    """Return the red-journeys file of a run, for the repair-ticket step."""
    record = {
        "pushed": run.pushed,
        "before": run.before,
        "journeys": [
            {
                "test": red.test,
                "journey": red.journey,
                "hits": [dataclasses.asdict(hit) for hit in red.hits],
                "crash": red.crash,
            }
            for red in run.journeys
        ],
    }
    return json.dumps(record, indent=2, ensure_ascii=False) + "\n"


def read_red(text: str) -> RedRun:
    """Return the run a red-journeys file records.

    Raises:
        RedJourneysError: the text is no red-journeys file, or a hit misses a field.
    """
    try:
        record: dict[str, Any] = json.loads(text)
        journeys = [_red(journey) for journey in record["journeys"]]
        return RedRun(record["pushed"], record["before"], tuple(journeys))
    except (KeyError, TypeError, ValueError) as error:
        msg = f"no red-journeys file: {error!r}"
        raise RedJourneysError(msg) from error


def _red(record: dict[str, Any]) -> RedJourney:
    hits = record["hits"]
    if any(set(hit) != HIT_FIELDS for hit in hits):
        msg = f"a hit misfits a hit's fields in {record['test']}"
        raise TypeError(msg)
    return RedJourney(
        record["test"], record["journey"], tuple(Hit(**hit) for hit in hits), record["crash"]
    )
