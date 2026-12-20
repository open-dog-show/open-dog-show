"""The regeneration program (ADR-0033, ADR-0074): a regeneration PR, the third PR kind.

Run as `python -m payload.programs.regenerate <context-home>` by whoever lands
a Payload or toolchain change that alters what the generator emits. On a clean
main it runs the generate program with no Slice changed, so a Fill file the new
shell no longer fits is kept red, never orphaned: the change behind it is the
approver's to amend. When nothing changed, the shell is already what the
generator emits and no pull request is needed. Otherwise it commits the
regenerated files onto `regenerate/<commit>`, pushes the branch and opens its
pull request into main through the GitHub port; a commit whose branch is made
already is refused before anything is written. The gate job judges that
branch as a regeneration PR: the read-only Gate holds it to generated files
alone, and the regenerate-and-compare Gate and the whole suite run on it; the
human approves it. It exits 0 once the pull request is opened or none is
needed, and 2 on a refused tree or branch.
"""

import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.context_model import load_context_model
from payload.programs.generate import generate_target
from payload.programs.github import GhCli, NewPullRequest
from payload.programs.pull_request_kind import regeneration_branch

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.generate import Generation
    from payload.programs.generator.orphans import BrokenFill
    from payload.programs.github import GitHub

    type Regenerate = Callable[[Path, str | None], Generation]

DONE, REFUSED = 0, 2


def _say(line: str) -> None:
    print(f"regenerate: {line}")  # noqa: T201 - the program's report


def title(context: str) -> str:
    """Return the regeneration PR's title."""
    return f"Regenerate the shell of {context}"


def body(changed: Sequence[str], kept_red: Sequence[BrokenFill]) -> str:
    """Return the regeneration PR's body: each file regenerated, and each Fill file kept red."""
    files = "\n".join(f"- `{path}`" for path in changed)
    red = "\n".join(f"- {fill.described}" for fill in kept_red)
    return (
        "A Payload or toolchain change alters what the generator emits, so every generated"
        " file is regenerated here and nowhere else (ADR-0033). It holds generated files alone,"
        " which the read-only Gate holds it to; the regenerate-and-compare Gate and the whole"
        " suite judge it, and the human approves it.\n\n"
        f"## Regenerated\n\n{files}\n\n"
        f"## Fill files kept red\n\n{red or 'None.'}\n"
    )


def regenerate(home: Path, github: GitHub, generate: Regenerate) -> int:
    """Regenerate the shell on a clean main and open its regeneration PR; see the module."""
    if git.dirty_paths(home) or git.branch(home) != git.MAIN:
        _say("refused; it runs on a clean main")
        return REFUSED
    head = git.head(home)
    branch = regeneration_branch(head)
    if git.has_branch(home, branch):
        _say(f"refused; {branch} exists already: this commit has been regenerated")
        return REFUSED
    generation = generate(home, None)
    changed = git.dirty_paths(home)
    if not changed:
        _say("the shell is already what the generator emits; no regeneration PR is needed")
        return DONE
    context = load_context_model(home).name
    git.switch_new(home, branch)
    git.commit_all(home, title(context))
    github.push(branch)
    proposed = body(changed, generation.report.kept_red)
    number = github.create_pull_request(NewPullRequest(branch, git.MAIN, title(context), proposed))
    _say(f"pull request #{number} regenerates the shell of {context} on {branch}")
    return DONE


def main(
    argv: Sequence[str], github: GitHub | None = None, generate: Regenerate | None = None
) -> int:
    """Regenerate at the context home `argv[0]`; 0 opened or none needed, 2 refused."""
    home = Path(argv[0])
    return regenerate(home, github or GhCli(home), generate or generate_target)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
