"""The Translation program: the Code model from the Context model, the repo and the ledger.

Run as `python -m payload.programs.translation.program <context-home> [--check | --fill]`.
It reads `context-model/` there in strict mode, the other Context models git
tracks in its repo and the ledger `code-model/translation.yml`.
Every run is a re-run (`rerun.py`): a ledger entry whose Hole the Draft no
longer raises is dropped and reported, and a filled Hole whose evidence or
input moved is open again. Before any of that, a run that writes or fills runs
the storm's check of invariant Rules (`rejection_findings`, the backstop of
HAR-MODEL-ONEREJ): a Rule refused with several reasons, or only by its
aggregate's lifecycle with no Guarantor, returns its Slice to its Storm, and so
does a command that sends a field its event marks as the id generator's
(`sent_marks`, the backstop of `id-mark-sent`); the run then writes nothing and
returns 1. With every Hole answered it reports each drift finding of the
committed `code-model/` (HAR-TR-DRIFT), then writes `code-model/` and the
ledger; with any open it writes nothing and prints the open Holes, as the
ledger would hold them before their choice, a re-opened one with its previous
fill, for the filler, and says the drift waits for them. With `--check` it
writes nothing and runs the translation check against the committed
`code-model/`. A refusal, a check finding or an open Hole returns 1.

With `--fill` it first runs the model step: the filler and the Verifier on
their Model assignments at the context's home, which is the target's root,
headless through `claude -p` there. It writes every filled Hole into the
ledger and reports how many it filled and each rejection, return and flag;
then it writes `code-model/` when every Hole is answered, none was rejected or
returned and the rounds ended before their cap. Either way a Code model its
schema refuses is reported and not written, and returns 1. A Verifier's flag rides on its
entry for the human and does not hold the Code model back. A refusal of the
Draft stops the step, the fills made before it kept in the ledger. A model
that did not answer halts the step: nothing is written and it prints `model
unavailable` naming the key.
"""

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.code_model import (
    CONTEXT_PATH,
    load_code_model,
    schema_findings,
    write_code_model,
)
from payload.programs.context_constraints.board import Board
from payload.programs.context_constraints.rules import rejection_findings
from payload.programs.context_constraints.scenarios import sent_marks
from payload.programs.context_model import CONTEXT_FILE, load_context_model
from payload.programs.context_model import DIRECTORY as CONTEXT_MODEL
from payload.programs.files import PAYLOAD, ModelFileError, yaml_text
from payload.programs.headless.claude import ClaudeCli, HeadlessError
from payload.programs.headless.step import ModelUnavailableError, StepFailedError
from payload.programs.judgement_set.model import HarnessRow, Section, load_judgement_set
from payload.programs.model_assignment import (
    TRANSLATION,
    AssignmentError,
    assigned_model,
    checking_model,
)
from payload.programs.repo_contexts import read_other_contexts
from payload.programs.schemas import ModelInvalidError
from payload.programs.translation.check import translation_check
from payload.programs.translation.draft import translate
from payload.programs.translation.filling import (
    Filler,
    Filling,
    Models,
    SameModelError,
    Sources,
    fill_rounds,
    report,
)
from payload.programs.translation.ledger import load_ledger, write_ledger
from payload.programs.translation.prompts import Grounding
from payload.programs.translation.refusals import SliceReturnedError, TranslationError
from payload.programs.translation.rerun import (
    carry_forward,
    drift_lines,
    dropped_lines,
    open_document,
    unloadable_line,
    waiting_line,
)

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.code_model import CodeModel
    from payload.programs.context_model import ContextModel
    from payload.programs.headless.claude import Headless
    from payload.programs.translation.draft import Translation
    from payload.programs.translation.rerun import Carried

JUDGEMENT_SET = PAYLOAD / "judgement-set.yml"
REFUSED = (TranslationError, ModelInvalidError, ModelFileError)
STEP_FAILED = (AssignmentError, SameModelError, StepFailedError, HeadlessError)


def run(home: Path) -> Translation:
    """Translate the context at `home` from its Context model, the repo's others and its ledger."""
    context = load_context_model(home)
    return translate(context, load_ledger(home, context.name), read_other_contexts(home))


def rerun(home: Path) -> Carried:
    """Re-run the Translation at `home`, its unclaimed entries dropped and reported."""
    context = load_context_model(home)
    ledger = load_ledger(home, context.name)
    carried = carry_forward(translate(context, ledger, read_other_contexts(home)), ledger)
    _report(dropped_lines(carried.dropped))
    return carried


def read_sources(home: Path, context: ContextModel) -> Sources:
    """Read what the Hole prompts carry: each Context model file and the Translation rows' words."""
    paths = (CONTEXT_FILE, *(s.source for s in context.slices))
    texts = {path: (home / CONTEXT_MODEL / path).read_text(encoding="utf-8") for path in paths}
    rows = load_judgement_set(JUDGEMENT_SET).rows
    groundings = {
        row.id: Grounding.of(row)
        for row in rows
        if isinstance(row, HarnessRow) and row.section is Section.TRANSLATION
    }
    return Sources(context, texts, groundings)


def _models(home: Path) -> Models:
    """Return the filler's and the Verifier's models from the target's effective assignments."""
    return Models(
        assigned_model(home, TRANSLATION.producer), checking_model(home, TRANSLATION.checker)
    )


def _report(lines: Sequence[object]) -> None:
    for line in lines:
        print(f"translation: {line}", file=sys.stderr)  # noqa: T201 - the program's report


def _returns_slices(home: Path) -> bool:
    """Report each Slice the storm's close would refuse here; return whether any.

    A Slice is refused when its invariant Rule the Code model cannot reject
    once, or when its command sends a field its event marks generated. The
    storm's close runs the same checks; this is their backstop, run before any
    write.
    """
    board = Board(load_context_model(home), read_other_contexts(home))
    lines = [SliceReturnedError(f.slice.name, f.reason) for f in rejection_findings(board)]
    lines += [SliceReturnedError(f.slice.name, f.reason) for f in sent_marks(board)]
    _report(lines)
    return bool(lines)


def fill(home: Path, headless: Headless) -> int:
    """Fill the open Holes at `home` through `headless`, write the ledger, then the Code model."""
    if _returns_slices(home):
        return 1
    filler = _filler(home, headless)
    try:
        filling = fill_rounds(filler, load_ledger(home, filler.sources.context.name))
    except ModelUnavailableError as halted:
        return _halted(halted, filler.models)
    write_ledger(home, filling.ledger)
    _report(report(filling))
    return _written(home, filler, filling)


def _filler(home: Path, headless: Headless) -> Filler:
    """Return the model step at `home`: its sources, `headless`, its models, and the Draft."""
    context = load_context_model(home)
    others = read_other_contexts(home)
    return Filler(
        read_sources(home, context),
        headless,
        _models(home),
        lambda ledger: translate(context, ledger, others),
    )


def _halted(halted: ModelUnavailableError, models: Models) -> int:
    """Print the halt, naming the key whose model did not answer; return 1."""
    key = TRANSLATION.producer if halted.requested == models.filler else TRANSLATION.checker
    print(f"model unavailable: `{key}` {halted}", file=sys.stderr)  # noqa: T201 - the halt
    return 1


def _written(home: Path, filler: Filler, filling: Filling) -> int:
    """Write the Code model the filled ledger answers in full; 1 when the step left any Hole.

    The ledger's entries no Hole raised any more are dropped first, as a re-run drops them.
    """
    if filling.refusal is not None:
        return 1
    carried = carry_forward(filler.translate(filling.ledger), filling.ledger)
    _report(dropped_lines(carried.dropped))
    if carried.dropped:
        write_ledger(home, carried.ledger)
    translation = carried.translation
    if not (filling.settled and translation.complete):
        _report(translation_check(translation, translation.model))
        return 1
    return _write(home, translation.model)


def _write(home: Path, model: CodeModel) -> int:
    """Report each drift finding of the committed Code model at `home`, then write `model`.

    A model the Code model schema refuses is reported and not written, and returns 1:
    the generator and every Gate read `code-model/` through the schema.
    """
    refused = schema_findings(model)
    if refused:
        _report(refused)
        return 1
    _report(_drift(home, model))
    write_code_model(home, model)
    return 0


def _drift(home: Path, model: CodeModel) -> tuple[str, ...]:
    """Return the drift lines of the committed Code model at `home`; none before the first."""
    if not (home / CONTEXT_PATH).is_file():
        return ()
    try:
        committed = load_code_model(home)
    except (ModelInvalidError, ModelFileError) as error:
        return (unloadable_line(error),)
    return drift_lines(model, committed)


def check(home: Path) -> int:
    """Run the translation check against the committed Code model at `home`; 1 on any finding."""
    findings = translation_check(run(home), load_code_model(home))
    _report(findings)
    return 1 if findings else 0


def write(home: Path) -> int:
    """Re-run the Translation at `home` and write it, or print its open Holes and write nothing."""
    if _returns_slices(home):
        return 1
    carried = rerun(home)
    translation = carried.translation
    if not translation.complete:
        print(yaml_text(open_document(translation, carried.ledger)))  # noqa: T201
        _report(translation_check(translation, translation.model))
        _report([waiting_line(len(translation.open))])
        return 1
    if carried.dropped:
        write_ledger(home, carried.ledger)
    return _write(home, translation.model)


def main(argv: Sequence[str], headless: Headless | None = None) -> int:
    """Translate the context home `argv[0]`, check it, or fill its Holes; 1 on any refusal."""
    home = Path(argv[0])
    try:
        if "--fill" in argv[1:]:
            return fill(home, headless or ClaudeCli(home))
        return check(home) if "--check" in argv[1:] else write(home)
    except (*REFUSED, *STEP_FAILED) as error:
        _report([str(error)])
        return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
