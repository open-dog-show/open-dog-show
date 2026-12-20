"""The tracker-event Touchpoints (ADR-0034): a human act on an issue or pull request, as it happens.

Run `python -m payload.programs.tracker_events <context-home> <event-name> <event-file>`
by the `harness-touchpoints` workflow, with the event GitHub raised and the
file holding its payload, `$GITHUB_EVENT_PATH`. It writes the Touchpoint the
event is to the `scoreboard` branch, attested, the moment it happens, so a
Stop whose ticket is never pushed again is recorded all the same:

- `issue_comment` created: a Handover is a Stop routed on its issue; any other
  comment a person wrote is a comment, on the issue, or on each ticket the
  pull request it is on closes;
- `pull_request_review` submitted with something said, and
  `pull_request_review_comment` created: a comment on each ticket the pull
  request closes;
- `issues` unlabeled: a `stopped:` label taken off is a Stop reopened, stamped
  by the issue's own event and waiting since the last Handover on it.

A comment by a bot account, or one a program posted under a person's login,
is no human act; a Handover is a Stop routed whoever posted it. A Handover the
workflow's own token posts raises no event, so the review job writes those it
issues. Any other event, or another action of these, writes nothing. The
program exits 0 once written or with nothing to write, 1 when a read or the
write fails, and 2 on an event it cannot read.
"""

import argparse
import json
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git, scoreboard, touchpoints
from payload.programs.github import GhCli, GitHubError, IssueEvent
from payload.programs.runner.handover import handover_kind, is_stopped_label
from payload.programs.scoreboard import ScoreboardError
from payload.programs.touchpoints import Said, Source, Touchpoint, said, stop_reopened

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from payload.programs.github import GitHub

WRITTEN, FAILED, REFUSED = 0, 1, 2
BOT_TYPE, BOT_LOGIN = "Bot", "[bot]"
UNLABELED = "unlabeled"


class TrackerEventError(Exception):
    """The event's payload is not the shape the program reads; the message names the field."""


def touchpoint_of(name: str, payload: Mapping[str, object], github: GitHub) -> Touchpoint | None:
    """Return the Touchpoint the event is; None for one that is no human act.

    Raises:
        TrackerEventError: a field the event's kind carries is missing or of another shape.
    """
    readers: dict[str, Callable[[Mapping[str, object], GitHub], Touchpoint | None]] = {
        "issue_comment": _commented,
        "pull_request_review": _reviewed,
        "pull_request_review_comment": _review_commented,
        "issues": _unlabelled,
    }
    reader = readers.get(name)
    return None if reader is None else reader(payload, github)


def _commented(payload: Mapping[str, object], github: GitHub) -> Touchpoint | None:
    if _text(payload, "action") != "created":
        return None
    issue = _mapping(payload, "issue")
    number = _number(issue, "number")
    on_pull = "pull_request" in issue
    tickets = github.pull_request(number).tickets if on_pull else (number,)
    return said(_said(Source.COMMENT, _mapping(payload, "comment"), "created_at"), tickets)


def _reviewed(payload: Mapping[str, object], github: GitHub) -> Touchpoint | None:
    review = _mapping(payload, "review")
    if _text(payload, "action") != "submitted" or not review.get("body"):
        return None
    pull = github.pull_request(_number(_mapping(payload, "pull_request"), "number"))
    return said(_said(Source.REVIEW, review, "submitted_at"), pull.tickets)


def _review_commented(payload: Mapping[str, object], github: GitHub) -> Touchpoint | None:
    if _text(payload, "action") != "created":
        return None
    pull = github.pull_request(_number(_mapping(payload, "pull_request"), "number"))
    return said(
        _said(Source.REVIEW_COMMENT, _mapping(payload, "comment"), "created_at"), pull.tickets
    )


def _unlabelled(payload: Mapping[str, object], github: GitHub) -> Touchpoint | None:
    label = _text(_mapping(payload, "label"), "name") if "label" in payload else ""
    if _text(payload, "action") != UNLABELED or not is_stopped_label(label):
        return None
    ticket = _number(_mapping(payload, "issue"), "number")
    taken = [e for e in github.events(ticket) if e.kind == UNLABELED and e.label == label]
    if not taken:
        return None
    handed_over = [c.at for c in github.comments(ticket) if handover_kind(c.body) is not None]
    return stop_reopened(ticket, IssueEvent(UNLABELED, taken[-1].at, label), handed_over)


def _said(source: Source, posted: Mapping[str, object], stamped: str) -> Said:
    user = _mapping(posted, "user")
    bot = user.get("type") == BOT_TYPE or _text(user, "login").endswith(BOT_LOGIN)
    body = posted.get("body") or ""
    if not isinstance(body, str):
        msg = f"the comment's `body` is {body!r}, not a text"
        raise TrackerEventError(msg)
    return Said(source, _number(posted, "id"), _text(posted, stamped), body, bot=bot)


def _mapping(document: Mapping[str, object], field: str) -> Mapping[str, object]:
    value = document.get(field)
    if not isinstance(value, Mapping):
        msg = f"the event's `{field}` is {value!r}, not an object"
        raise TrackerEventError(msg)
    return value


def _text(document: Mapping[str, object], field: str) -> str:
    value = document.get(field)
    if not isinstance(value, str):
        msg = f"the event's `{field}` is {value!r}, not a text"
        raise TrackerEventError(msg)
    return value


def _number(document: Mapping[str, object], field: str) -> int:
    value = document.get(field)
    if not isinstance(value, int) or isinstance(value, bool):
        msg = f"the event's `{field}` is {value!r}, not a number"
        raise TrackerEventError(msg)
    return value


def _payload(path: Path) -> Mapping[str, object]:
    try:
        document = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as unread:
        msg = f"the event file {path} is no JSON: {unread}"
        raise TrackerEventError(msg) from unread
    if not isinstance(document, Mapping):
        msg = f"the event file {path} holds no JSON object"
        raise TrackerEventError(msg)
    return document


def _arguments(argv: Sequence[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="tracker_events", description=__doc__.split("\n")[0])
    parser.add_argument("home", type=Path, help="the context's home, in a checkout of the target")
    parser.add_argument("event", help="the event's name, as GitHub raised it")
    parser.add_argument("payload", type=Path, help="the file holding the event's payload")
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None, github: GitHub | None = None) -> int:
    """Write the Touchpoint the event `argv` names is; see the module for the exit codes."""
    arguments = _arguments(argv)
    port = github or GhCli(arguments.home)
    try:
        seen = touchpoint_of(arguments.event, _payload(arguments.payload), port)
    except TrackerEventError as unread:
        print(f"tracker events: {unread}", file=sys.stderr)  # noqa: T201 - why nothing was written
        return REFUSED
    except GitHubError as failed:
        print(f"tracker events: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    try:
        scoreboard.write(
            port, touchpoints.records([] if seen is None else [seen]), scoreboard.ci_stamp()
        )
    except (GitHubError, ScoreboardError, git.GitError) as failed:
        print(f"tracker events: {failed}", file=sys.stderr)  # noqa: T201 - what failed
        return FAILED
    print(f"tracker events: {arguments.event}: {seen.kind.value if seen else 'no human act'}")  # noqa: T201 - what was written
    return WRITTEN


if __name__ == "__main__":
    sys.exit(main())
