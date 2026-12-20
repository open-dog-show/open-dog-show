"""The board view program (ADR-0041, ADR-0052): a storm's board as a local, read-only HTML page.

Run as `python -m payload.programs.board_view.program board <context-home> <page>`
to write the board page of the Context model at the context's home, read in
the draft mode so that a board mid-storm shows as it stands. Run
`python -m payload.programs.board_view.program timeline <board-file> <page>` to
write the timeline page of a Big Picture board. Either way the page is
generated whole on every run, never edited, and the human refreshes it after
each batch; where CI hosts it is not this program's to decide. The plain-text
rendering the personas read is the model check's `--render`, not this program's.

It exits 0 once the page is written, and 1 when its input cannot be read:
a missing file, or a document that misfits its schema, each finding printed.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.big_picture_board import load_board
from payload.programs.board_view.board import board_view
from payload.programs.board_view.pages import render_board, render_timeline
from payload.programs.board_view.timeline import timeline_view
from payload.programs.context_model import check_documents, parse_context_model, read_documents
from payload.programs.files import ModelFileError, write_text
from payload.programs.schemas import Mode, ModelInvalidError

if TYPE_CHECKING:
    from collections.abc import Sequence

WRITTEN, REFUSED = 0, 1
BOARD, TIMELINE = "board", "timeline"


class _UnreadableError(Exception):
    """The program's input cannot be read; each finding names its file."""

    def __init__(self, found: Sequence[str]) -> None:
        """Hold every finding about the input."""
        super().__init__(found[0])
        self.found = tuple(found)


def _board_page(home: Path) -> str:
    """Return the board page of the Context model at `home`, read in draft mode."""
    try:
        documents = read_documents(home)
    except ModelFileError as error:
        raise _UnreadableError([str(error)]) from error
    found = check_documents(documents, Mode.DRAFT)
    if found:
        raise _UnreadableError(found)
    return render_board(board_view(parse_context_model(documents, Mode.DRAFT)))


def _timeline_page(board_file: Path) -> str:
    """Return the timeline page of the Big Picture board in `board_file`."""
    try:
        return render_timeline(timeline_view(load_board(board_file)))
    except (ModelFileError, ModelInvalidError) as error:
        raise _UnreadableError([str(error)]) from error


def _arguments(argv: Sequence[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="board_view", description=__doc__.split("\n")[0])
    views = parser.add_subparsers(dest="view", required=True)
    board = views.add_parser(BOARD, help="a Context model's board")
    board.add_argument("source", type=Path, help="the context's home, holding context-model/")
    board.add_argument("page", type=Path, help="the HTML file to write")
    timeline = views.add_parser(TIMELINE, help="a Big Picture board's timeline")
    timeline.add_argument("source", type=Path, help="the Big Picture board file")
    timeline.add_argument("page", type=Path, help="the HTML file to write")
    return parser.parse_args(argv)


def main(argv: Sequence[str]) -> int:
    """Write the page `argv` names; return 1 when its input cannot be read."""
    arguments = _arguments(argv)
    page = _board_page if arguments.view == BOARD else _timeline_page
    try:
        html = page(arguments.source)
    except _UnreadableError as error:
        for finding in error.found:
            print(f"board view: {finding}", file=sys.stderr)  # noqa: T201 - the program's report
        return REFUSED
    write_text(arguments.page, html)
    print(f"board view: wrote {arguments.page}")  # noqa: T201 - the program's report
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
