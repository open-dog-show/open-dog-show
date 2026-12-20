"""The model check (ADR-0041): a Context model and its journeys, in draft or in strict mode.

The draft mode runs mid-storm: a model must fit the draft shape to be read at
all, and every gap the close would refuse is reported without failing. The
strict mode runs at the storm's close and in CI: any gap fails. A gap is a
part the strict schema demands, or a broken constraint of `context_constraints`
(HAR-STORM-08), each named by its tool rule; the constraints read the model
once it fits the draft shape, beside the repo's other Context models.

At the close, the strict mode also runs the missing-step check over the
storm branch's own commits, those since `--storm-base` (ADR-0045): each
mandatory step with no `Storm-step` commit is printed as a silent Deviation,
which fails nothing, since the close is the human's to judge with it. A
storm reopened on a returned Slice owes only the steps from the one its
`Storm-reopened` trailer names (`storm_steps`).

Run as `python -m payload.programs.model_check <context-home> [--strict]
[--storm-base <ref>] [--journeys <dir>] [--render]`. It reads `context-model/`
at the context's home, the other Context models git tracks in its repo and,
when given, the journey files under `<dir>`; it prints each finding to stderr
and, with `--render`, the board's text rendering (`board_text`) to stdout.
"""

import argparse
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import board_text, storm_steps
from payload.programs.context_constraints import constraints
from payload.programs.context_model import (
    DIRECTORY,
    check_documents,
    parse_context_model,
    read_documents,
)
from payload.programs.files import ModelFileError
from payload.programs.git import GitError
from payload.programs.journeys import check_journeys, read_journey_documents
from payload.programs.repo_contexts import read_other_contexts
from payload.programs.schemas import Mode

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

    from payload.programs.context_constraints.other_context import OtherContext
    from payload.programs.context_model import ContextModelDocuments


@dataclass(frozen=True)
class ModelDocuments:
    """What one model check reads: a Context model's documents, the journeys, the repo's others."""

    context_model: ContextModelDocuments
    journeys: Mapping[str, object]
    others: tuple[OtherContext, ...] = ()


@dataclass(frozen=True)
class Report:
    """A model check's findings: errors no mode reads past, and the gaps the close refuses."""

    errors: tuple[str, ...]
    gaps: tuple[str, ...]

    def passed(self, mode: Mode) -> bool:
        """Whether the check passes in `mode`: draft fails only on errors, strict on any finding."""
        return not self.errors and (mode is Mode.DRAFT or not self.gaps)


def check(documents: ModelDocuments) -> Report:
    """Return the errors against the draft shape, and the gaps against the strict one.

    The constraints run only on a Context model that fits the draft shape, since
    one that does not cannot be read as a model at all.
    """
    draft = check_documents(documents.context_model, Mode.DRAFT)
    errors = draft + check_journeys(documents.journeys, Mode.DRAFT)
    gaps = tuple(gap for gap in _findings(documents, Mode.STRICT) if gap not in errors)
    if not draft:
        gaps += _constraint_gaps(documents)
    return Report(errors, gaps)


def _constraint_gaps(documents: ModelDocuments) -> tuple[str, ...]:
    """Return each broken constraint as a finding, its file named as the schema's findings are."""
    model = parse_context_model(documents.context_model, Mode.DRAFT)
    return tuple(
        f"{v.path.removeprefix(f'{DIRECTORY}/')}: {v.reason} [{v.rule}]"
        for v in constraints.check(model, documents.others)
    )


def _findings(documents: ModelDocuments, mode: Mode) -> tuple[str, ...]:
    return check_documents(documents.context_model, mode) + check_journeys(documents.journeys, mode)


class NotRenderedError(Exception):
    """The Context model misfits even the draft shape, so it has no rendering; names why."""


def board_rendering(home: Path) -> str:
    """Return the board's text rendering, as `--render` prints it mid-storm, for the persona pass.

    Raises:
        ModelFileError: a model file cannot be read.
        NotRenderedError: a document misfits the draft shape.
    """
    documents = read_documents(home)
    errors = check_documents(documents, Mode.DRAFT)
    if errors:
        msg = f"the board has no rendering until it fits the draft shape: {'; '.join(errors)}"
        raise NotRenderedError(msg)
    return board_text.render(parse_context_model(documents, Mode.DRAFT))


def report_lines(report: Report, mode: Mode) -> list[str]:
    """Return the report's lines: errors, then gaps, each saying whether it fails in `mode`."""
    gap = "error" if mode is Mode.STRICT else "gap"
    return [f"error: {e}" for e in report.errors] + [f"{gap}: {g}" for g in report.gaps]


def _storm_deviations(home: Path, base: str | None) -> list[str]:
    """Return the storm's silent Deviations as report lines, none unless the close names a base."""
    found = storm_steps.storm_deviations(home, base) if base else ()
    return [f"deviation: {deviation}" for deviation in found]


def _arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="model_check", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, holding context-model/")
    parser.add_argument("--strict", action="store_true", help="fail on any gap (the close)")
    parser.add_argument("--journeys", type=Path, help="the journeys/ directory to check too")
    parser.add_argument("--render", action="store_true", help="print the board's text rendering")
    parser.add_argument("--storm-base", help="at the close, check the storm's steps since this ref")
    arguments = parser.parse_args(argv)
    if arguments.storm_base and not arguments.strict:
        parser.error("--storm-base checks the storm's steps at the close, so it needs --strict")
    return arguments


def main(argv: Sequence[str]) -> int:
    """Check the Context model at `argv`'s home; return 1 when the check fails in its mode."""
    arguments = _arguments(argv)
    mode = Mode.STRICT if arguments.strict else Mode.DRAFT
    try:
        journeys = read_journey_documents(arguments.journeys) if arguments.journeys else {}
        others = read_other_contexts(arguments.home)
        documents = ModelDocuments(read_documents(arguments.home), journeys, others)
    except ModelFileError as error:
        print(f"model check: {error}", file=sys.stderr)  # noqa: T201 - the program's report
        return 1
    report = check(documents)
    try:
        deviations = _storm_deviations(arguments.home, arguments.storm_base)
    except GitError as error:
        print(f"model check: the storm's history: {error}", file=sys.stderr)  # noqa: T201 - why
        return 1
    for line in [*report_lines(report, mode), *deviations]:
        print(f"model check ({mode}): {line}", file=sys.stderr)  # noqa: T201 - the program's report
    if not report.passed(mode):
        return 1
    if arguments.render:
        rendering = board_text.render(parse_context_model(documents.context_model, mode))
        sys.stdout.flush()
        sys.stdout.buffer.write(rendering.encode("utf-8"))  # UTF-8 whatever the console's encoding
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
