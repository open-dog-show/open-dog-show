"""The Translation's one command (ADR-0027, ADR-0033, ADR-0061): translate, regenerate, open its PR.

Run as `python -m payload.programs.translation.publish <context-home>`, the
command the Translation skill holds. The work tree must be clean but for the
Wire mapping, `wire-mapping/`, which only a Translation writes (ADR-0033) and
which is committed with it, on main or on the context's Translation branch,
`translation/<context>`; from main the branch is made, and refused once
made. It runs the Translation
with its model step (`program.py --fill`), and stops there, committing
nothing, when the step does not finish:
a Hole left open, a fill rejected, a Slice returned, a refusal or a halt. It
then runs the generate program since the last Translation merged to main,
and stops the same way when the generator refuses the Code model the
Translation wrote, reporting the constraints it breaks. Otherwise it
commits what both wrote onto the branch as the Translation, pushes the branch
and opens its pull request into main, or edits the body of the one already
open, through the GitHub port (`pull_request.py`). A held Translation is re-run
the same way once a Storm amends its models. It exits 0 once the pull request
is opened or updated, 1 when the Translation stopped, and 2 on a refused tree
or branch.
"""

import sys
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.code_model import CONTEXT_PATH, code_model_documents, load_code_model
from payload.programs.context_model import load_context_model
from payload.programs.generate import generate_target, last_live, last_translation
from payload.programs.generator.constraints import ModelConstraintError
from payload.programs.github import GhCli, NewPullRequest
from payload.programs.pull_request_kind import translation_branch
from payload.programs.revision_tree import tree_at
from payload.programs.translation import program
from payload.programs.translation.drift import drift
from payload.programs.translation.ledger import LEDGER_PATH, load_ledger
from payload.programs.translation.pull_request import (
    TranslationPr,
    body,
    ledger_changes,
    title,
)
from payload.programs.wire_mapping import DIRECTORY as WIRE_MAPPING

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.code_model import CodeModel
    from payload.programs.generate import Generation
    from payload.programs.github import GitHub
    from payload.programs.translation.ledger import Ledger

PUBLISHED, STOPPED, REFUSED = 0, 1, 2


@dataclass(frozen=True)
class Steps:
    """The two programs the command runs at the home: the Translation, then the generation.

    `generate` takes the commit of the last Translation merged to main, `--since`.
    """

    translate: Callable[[Path], int]
    generate: Callable[[Path, str | None], Generation]


@dataclass(frozen=True)
class OnMain:
    """What main holds of the context where the branch forked: the commit, ledger and Code model."""

    fork: str
    ledger: Ledger | None
    code_model: CodeModel | None


def _translated(home: Path) -> int:
    """Run the Translation with its model step at `home`, as the program's command line does."""
    return program.main([str(home), "--fill"])


STEPS = Steps(_translated, generate_target)


def _say(line: str) -> None:
    print(f"translation: {line}")  # noqa: T201 - the program's report


def refusal(home: Path, branch: str) -> str | None:
    """Return why the Translation may not run on the checked-out branch; None when it may.

    From main the branch is made, so one made already, by an earlier run, is
    refused rather than resumed: it may be one whose pull request has merged,
    and a held one lacks the Storm's amendments on main until main is merged in.
    """
    current = git.branch(home)
    if current == git.MAIN and git.has_branch(home, branch):
        return (
            f"{branch} exists already: switch to it and merge main into it,"
            " or delete it if its pull request is done"
        )
    if current not in {git.MAIN, branch}:
        return f"run it on main or on {branch}, not on {current}"
    return None


def on_main(home: Path, context: str) -> OnMain:
    """Return the ledger and the Code model main holds, where the branch forked from it."""
    fork = git.merge_base(home, "HEAD", git.fetched(home, git.MAIN))
    with tree_at(home, fork) as root:
        ledger = load_ledger(root, context) if (root / LEDGER_PATH).is_file() else None
        model = load_code_model(root) if (root / CONTEXT_PATH).is_file() else None
    return OnMain(fork, ledger, model)


def pull_request_of(home: Path, main_held: OnMain, generation: Generation) -> TranslationPr:
    """Return the Translation PR's content: the work tree's ledger and Code model against main's."""
    context = load_context_model(home).name
    ledger = load_ledger(home, context)
    found = None
    if main_held.code_model is not None:
        derived = code_model_documents(load_code_model(home))
        found = tuple(str(d) for d in drift(derived, code_model_documents(main_held.code_model)))
    changes = ledger_changes(main_held.ledger, ledger)
    moved = git.changed_paths(home, main_held.fork, "HEAD")
    wire = tuple(path for path in moved if path.startswith(f"{WIRE_MAPPING}/"))
    live = last_live(home, generation.report)
    return TranslationPr(context, changes, found, generation, live, wire)


def opened(github: GitHub, branch: str, pr: TranslationPr) -> int:
    """Open the branch's pull request into main, or edit the open one's body; return its number."""
    existing = github.open_pull_request(branch)
    if existing is None:
        return github.create_pull_request(
            NewPullRequest(branch, git.MAIN, title(pr.context), body(pr))
        )
    github.edit_pull_request(existing.number, body(pr))
    return existing.number


def outside_wire_mapping(home: Path) -> tuple[str, ...]:
    """Return each change in the work tree outside the home's Wire mapping, from the repo's root."""
    root = git.toplevel(home)
    folder = home / WIRE_MAPPING
    wire = folder.resolve().relative_to(root.resolve()).as_posix() if root else WIRE_MAPPING
    return tuple(path for path in git.dirty_paths(home) if not path.startswith(f"{wire}/"))


def _generated(home: Path, steps: Steps) -> Generation | None:
    """Run the Translation, then the generation; None when either stopped.

    The Translation reports its own stop; a generator refusal is reported here.
    """
    if steps.translate(home):
        return None
    try:
        return steps.generate(home, last_translation(home, "HEAD"))
    except ModelConstraintError as refused:
        _say(f"the generator refuses the Code model: {refused}")
        return None


def publish(home: Path, github: GitHub, steps: Steps) -> int:
    """Run the Translation at `home`, regenerate, commit, push and open its PR; see the module."""
    dirty = outside_wire_mapping(home)
    if dirty:
        _say("refused; the Translation commits the work tree, so commit or drop:")
        print("\n".join(f"  {path}" for path in dirty))  # noqa: T201 - the program's report
        return REFUSED
    context = load_context_model(home).name
    branch = translation_branch(context)
    refused = refusal(home, branch)
    if refused is not None:
        _say(f"refused; {refused}")
        return REFUSED
    if git.branch(home) == git.MAIN:
        git.switch_new(home, branch)
    main_held = on_main(home, context)
    generation = _generated(home, steps)
    if generation is None:
        _say("the Translation stopped; nothing is committed or pushed")
        return STOPPED
    if git.dirty_paths(home):
        git.commit_all(home, title(context))
    github.push(branch)
    number = opened(github, branch, pull_request_of(home, main_held, generation))
    _say(f"pull request #{number} holds the Translation of {context} on {branch}")
    return PUBLISHED


def main(argv: Sequence[str], github: GitHub | None = None, steps: Steps | None = None) -> int:
    """Publish the Translation of the context home `argv[0]`; 0 opened, 1 stopped, 2 refused."""
    home = Path(argv[0])
    return publish(home, github or GhCli(home), steps or STEPS)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
