"""The board comment (ADR-0041, as amended from #189): a storm PR's link to its board page.

Run as `python -m payload.programs.viewer_comment.program <project> <home> <pull> <link> <commit>
[--merged]` from the checkout whose repository holds the pull request, as the
Spec workflow does on every push to a storm pull request and again at its
merge, with `--merged`, once it has written the board page and uploaded it
unzipped. `project` and `home` are the Payload's project and the context's
home, each relative to the repository root as its repository variables give
them; `link` is the artifact's URL and `commit` the commit the page was built
from. It posts the board comment, or edits the one CI posted, with the link,
whether the board is of the storm's latest push or of the merged storm, and
the command that rebuilds the page from that commit, since the artifact
expires.

It exits 0 once the comment is current, and 1 when reading or writing the
pull request's comments fails, the reason printed.
"""

import argparse
import posixpath
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.github import GhCli, GitHubError
from payload.programs.viewer_comment.comment import ViewerLink, post

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.github import GitHub

DONE, FAILED = 0, 1
BOARD_VIEW = "payload.programs.board_view.program"
PAGE = "$PWD/board.html"
LATEST, MERGED = "of the storm's latest push", "of the merged storm"


def rebuild_command(project: str, home: str) -> str:
    """Return the command that writes the board page again, run from the repository root.

    `$PWD` is expanded by the shell before uv enters the project, so the home
    resolves from the root as its repository variable does, and the page is
    written at the root.
    """
    source = posixpath.normpath(f"$PWD/{home}")
    directory = posixpath.normpath(project)
    return (
        f"uv run --locked --no-dev --directory {directory} python -m {BOARD_VIEW} board "
        f'"{source}" "{PAGE}"'
    )


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="viewer_comment", description=__doc__.split("\n")[0])
    parser.add_argument("project", help="the Payload's project, relative to the repository root")
    parser.add_argument("home", help="the context's home, relative to the repository root")
    parser.add_argument("pull", type=int, help="the storm pull request's number")
    parser.add_argument("link", help="the uploaded board page's artifact URL")
    parser.add_argument("commit", help="the commit the board page was built from")
    parser.add_argument(
        "--merged", action="store_true", help="the page is the board of the merge commit"
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Post or edit the board comment `argv` names; return 0 once current, 1 when it failed."""
    arguments = _arguments(argv)
    board = ViewerLink(
        "board",
        "Board",
        arguments.link,
        arguments.commit,
        qualifier=MERGED if arguments.merged else LATEST,
        rebuild=rebuild_command(arguments.project, arguments.home),
    )
    try:
        said = post(arguments.pull, board, github or GhCli(Path.cwd()))
    except GitHubError as failed:
        print(f"viewer comment: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    print(f"viewer comment: {said}")  # noqa: T201 - what was done
    return DONE


if __name__ == "__main__":
    sys.exit(main())
