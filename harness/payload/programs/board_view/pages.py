"""The viewer's two pages, each one self-contained HTML file: the board and the timeline.

A page is HTML and CSS only, no script and no form (ADR-0054), so nothing on
it writes back; its first line after the doctype says it is generated. Every
text from the model is escaped. The same view renders the same bytes on
every run.
"""

from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs.board_view.stickies import StickyKind

if TYPE_CHECKING:
    from payload.programs.board_view.board import BoardView
    from payload.programs.board_view.timeline import TimelineView

TEMPLATES = Path(__file__).parent / "templates"

# Brandolini's colour for each kind; he gives a domain service none, so it is grey.
BOARD_LEGEND = (
    (StickyKind.EVENT.css, "event (orange)"),
    (StickyKind.COMMAND.css, "command (blue)"),
    (StickyKind.ACTOR.css, "actor (small yellow)"),
    (StickyKind.AGGREGATE.css, "aggregate (large yellow)"),
    (StickyKind.POLICY.css, "policy (lilac)"),
    (StickyKind.READ_MODEL.css, "read model (green)"),
    (StickyKind.EXTERNAL_SYSTEM.css, "external system (pink)"),
    (StickyKind.DOMAIN_SERVICE.css, "domain service (grey, no colour of Brandolini's)"),
    ("hot-spot", "open Hot spot (purple outline)"),
)
TIMELINE_LEGEND = (
    (StickyKind.EVENT.css, "event (orange; framed when pivotal)"),
    (StickyKind.ACTOR.css, "actor (small yellow)"),
    (StickyKind.EXTERNAL_SYSTEM.css, "external system (pink)"),
    ("hot-spot", "open Hot spot (purple outline)"),
)


def render_board(view: BoardView) -> str:
    """Return the board page for a Context model's board."""
    return _templates().get_template("board.html.j2").render(board=view, legend=BOARD_LEGEND)


def render_timeline(view: TimelineView) -> str:
    """Return the timeline page for a Big Picture board."""
    template = _templates().get_template("timeline.html.j2")
    return template.render(timeline=view, legend=TIMELINE_LEGEND)


def _templates() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES),
        undefined=StrictUndefined,
        autoescape=True,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
    )
