"""The implement action at its command line (ADR-0021, ADR-0032, ADR-0047): one Slice ticket.

Run `python -m payload.programs.implement.program <context-home> <ticket>`.
It reads the Slice ticket and refuses one whose body names no Slice, names
a Slice of another context or one the home's Context model lacks, or that the
frontier holds back: an open ticket blocks it, someone is assigned it, or a
Stop took it off. A re-fill ticket names the Translation branch its pull
request merges into, which must be the context's: the action fetches that
branch, reads the Context model at its tip, and, on a clean work tree, checks
out the re-fill's own branch, cut from that tip unless a run cut short left
it, so the run starts from the Translation wherever the work tree stood and
never on the branch an earlier Slice ticket of the same Slice left behind.
It then assigns the ticket to whoever runs it, taking it
off the frontier, and starts the implement run:
headless, on the `implement` Model assignment's effective model, at the
repository's root, with edits accepted and the method's commands allowed,
git, the Payload's programs and the test runner of the stack the home's
`harness.yml` names, which also holds the assignment,
on the prompt `prompt.py` writes. The run works the Slice Rule by Rule and
ends with a green Evidence report or a Stop of its own.

The run's `modelUsage` is checked against the assignment. When the model
refused, or another model answered, the action halts: it issues the Stop of
kind model unavailable on the ticket, its Handover naming both models and
carrying the last Evidence report there is, and exits 1; it never retries
on another model. A transient error is retried on the same model. It exits
0 when the assigned model ran, printing what the run answered, and 2 when
it starts no run or the run fails for another reason, the reason printed.
Reading the ticket and assigning it are two tracker calls, so two sessions
started on one ticket at once may both take it; the frontier offers a ticket
to one session at a time, and the second session's ticket is then assigned.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.context_model import load_context_model
from payload.programs.files import ModelFileError
from payload.programs.frontier.order import holding
from payload.programs.github import GhCli, GitHubError
from payload.programs.headless.claude import HeadlessError, WorkingClaudeCli
from payload.programs.headless.step import ModelUnavailableError, StepFailedError, ask
from payload.programs.implement.prompt import (
    ImplementRequest,
    StackRunner,
    branch,
    implement_prompt,
)
from payload.programs.model_assignment import AssignmentError, assigned_model
from payload.programs.pull_request_kind import translation_branch
from payload.programs.revision_tree import tree_at
from payload.programs.runner.handover import StopKind, problems
from payload.programs.runner.stop import StopRequest, handover_of, issue, keep
from payload.programs.schemas import ModelInvalidError
from payload.programs.slice_tickets.program import SLICE
from payload.programs.slice_tickets.ticket import named_slice
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.context_model import ContextModel
    from payload.programs.github import GitHub
    from payload.programs.headless.claude import Headless
    from payload.programs.slice_tickets.ticket import NamedSlice

RAN, HALTED, NOT_RUN = 0, 1, 2
KEY = "implement"
FAILURES = (
    AssignmentError,
    StepFailedError,
    HeadlessError,
    GitHubError,
    git.GitError,
    ModelFileError,
    ModelInvalidError,
)


class RefusedError(Exception):
    """The action starts no run on the ticket; the message says why."""


def request_of(home: Path, ticket: int, github: GitHub) -> ImplementRequest:
    """Return what the run on the ticket is handed, or raise naming why it starts none.

    A re-fill's Slice is read from the Context model at its Translation branch's tip.

    Raises:
        RefusedError: the ticket names no Slice of the home's context, a re-fill
            names another branch than the context's Translation branch, or the
            frontier holds it.
        ModelFileError: a model file is not YAML.
        ModelInvalidError: a model file misfits its schema.
        GitError: the re-fill's Translation branch cannot be fetched.
    """
    body = github.read_issue(ticket).body
    named = named_slice(body)
    if named is None:
        msg = f"#{ticket} names no Slice: it is no Slice ticket"
        raise RefusedError(msg)
    _merges_into(ticket, named)
    _on_the_frontier(ticket, github)
    model = _model_of(home, named.translation)
    if named.context != model.name:
        msg = f"#{ticket} is a Slice of {named.context}, and the home holds {model.name}"
        raise RefusedError(msg)
    slice_ = next((each for each in model.slices if each.name == named.slice_), None)
    if slice_ is None:
        msg = f"#{ticket} names {named.slice_}, which {model.name}'s Context model lacks"
        raise RefusedError(msg)
    runner = stack_runner(home)
    return ImplementRequest(ticket, body, model.name, slice_, home, runner, named.translation)


def _merges_into(ticket: int, named: NamedSlice) -> None:
    """Refuse a re-fill ticket naming another branch than its context's Translation branch."""
    expected = translation_branch(named.context)
    if named.translation is not None and named.translation != expected:
        msg = (
            f"#{ticket} merges into `{named.translation}`, which is not"
            f" {named.context}'s Translation branch, `{expected}`"
        )
        raise RefusedError(msg)


def _model_of(home: Path, translation: str | None) -> ContextModel:
    """Return the home's Context model: in the work tree, or at the Translation branch's tip."""
    if translation is None:
        return load_context_model(home)
    git.fetch(home, translation)
    with tree_at(home, git.fetched(home, translation)) as tip:
        return load_context_model(tip)


def check_out_refill(request: ImplementRequest) -> None:
    """Check out a re-fill's own branch, cut from its Translation branch's tip unless it exists.

    A Slice ticket's run cuts or carries on with its branch itself, as its prompt says.

    Raises:
        RefusedError: the work tree holds a change git does not ignore.
        GitError: git cannot check the branch out.
    """
    if request.translation is None:
        return
    root = _root(request.home)
    dirty = git.dirty_paths(root)
    if dirty:
        msg = f"#{request.ticket} re-fills on a work tree that is not clean: {', '.join(dirty)}"
        raise RefusedError(msg)
    name = branch(request)
    if git.has_branch(root, name):
        git.switch(root, name)
    else:
        git.switch_new(root, name, git.fetched(root, request.translation))


def stack_runner(home: Path, project: Path = profile.PAYLOAD_PROJECT) -> StackRunner:
    """Return the test runner of the stack the home's `harness.yml` names, run over the home.

    The run works at the repository's root, so the runner is given the home's
    path from there, and the path of the Payload's project, whose pinned tools
    run; a project outside the home's work tree is given whole.
    """
    folder = git.folder_in_work_tree(home) or "."
    tools = _from_root(home, project)
    match load_target_config(home).stack:
        case Stack.TYPESCRIPT:
            return StackRunner(
                profile.run_by_title(folder, tools), profile.run_by_title_rule(tools)
            )


def _from_root(home: Path, project: Path) -> str:
    """Return `project`'s path from the root of `home`'s work tree, or whole when outside it."""
    top = git.toplevel(home)
    if top is not None and project.resolve().is_relative_to(top.resolve()):
        return project.resolve().relative_to(top.resolve()).as_posix()
    return project.as_posix()


def _on_the_frontier(ticket: int, github: GitHub) -> None:
    """Refuse a ticket that is not an open Slice ticket, or that the frontier holds back.

    One already assigned is refused too: a run cut short is taken again once
    the human unassigns its ticket.
    """
    tracked = next(
        (each for each in github.tracked_issues(SLICE.name) if each.number == ticket), None
    )
    why = "not an open Slice ticket" if tracked is None else holding(tracked)
    if why:
        msg = f"#{ticket} is off the frontier: {why}"
        raise RefusedError(msg)


def halt(request: ImplementRequest, halted: ModelUnavailableError, github: GitHub) -> list[str]:
    """Issue the model-unavailable Stop for the halted run; return why, when nothing was posted."""
    stop = StopRequest(
        home=request.home,
        ticket=request.ticket,
        kind=StopKind.MODEL_UNAVAILABLE,
        subject=request.slice_.name,
        diagnosis=f"The `{KEY}` run halted: it {halted}. No other model is tried in its place.",
    )
    handover = handover_of(stop, github)
    refusals = list(problems(handover))
    if not refusals:
        issue(github, request.ticket, handover)
        keep(request.home, handover)
    return refusals


def implement(request: ImplementRequest, github: GitHub, headless: Headless) -> str:
    """Take the ticket and run it on its model; return what the run answered.

    Raises:
        ModelUnavailableError: the model refused, or another answered.
        AssignmentError: the key's assignment is one no model runs.
        StepFailedError: the run failed for another reason than its model.
    """
    model = assigned_model(request.home, KEY)
    github.assign_to_self(request.ticket)
    return ask(headless, model, implement_prompt(request)).text


def _root(home: Path) -> Path:
    return git.toplevel(home) or home


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="implement", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, holding its models")
    parser.add_argument("ticket", type=int, help="the Slice ticket's issue number")
    return parser.parse_args(argv)


def main(
    argv: Sequence[str] | None = None,
    github: GitHub | None = None,
    headless: Headless | None = None,
) -> int:
    """Run the implement action `argv` asks for: 0 once run, 1 halted, 2 not run or failed."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        request = request_of(arguments.home, arguments.ticket, port)
        check_out_refill(request)
    except RefusedError as refused:
        print(f"implement: refused: {refused}", file=sys.stderr)  # noqa: T201 - why it refused
        return NOT_RUN
    except FAILURES as failed:
        print(f"implement: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return NOT_RUN
    cli = WorkingClaudeCli(_root(arguments.home), request.tests.rule)
    return _run(request, port, headless or cli)


def _run(request: ImplementRequest, github: GitHub, headless: Headless) -> int:
    """Run the request; print its answer, or halt it with its Stop, or say why it failed."""
    try:
        answer = implement(request, github, headless)
    except ModelUnavailableError as halted:
        print(f"implement: model unavailable: `{KEY}` {halted}", file=sys.stderr)  # noqa: T201 - the halt
        for refusal in halt(request, halted, github):
            print(f"implement: the Stop was refused: {refusal}", file=sys.stderr)  # noqa: T201 - why
        return HALTED
    except FAILURES as failed:
        print(f"implement: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return NOT_RUN
    print(answer)  # noqa: T201 - what the run answered
    return RAN


if __name__ == "__main__":
    sys.exit(main())
