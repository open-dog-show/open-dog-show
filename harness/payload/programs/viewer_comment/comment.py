"""A generated viewer's comment on a pull request (ADR-0041, as amended from #189).

CI uploads a viewer page as an unzipped Actions artifact, which a signed-in
collaborator opens in the browser from its URL, and links it from one comment
per pull request and kind of page. The comment opens with a hidden marker
naming its kind, so the comments of two kinds of page never collide, and
each run edits the one CI posted rather than adding another. It names the
short commit the page was built from, says the link lasts only as long as the
run's artifacts, and says where the page is found once it has expired: the
command that rebuilds it, or the file that holds it in the repo.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.runner.counter import CI_AUTHOR

if TYPE_CHECKING:
    from payload.programs.github import Comment, GitHub

MARKER = "<!-- harness:viewer {kind} -->"
SHORT_COMMIT = 7
EXPIRY = "The link lasts as long as the run's artifacts. Once it has expired,"


@dataclass(frozen=True)
class ViewerLink:
    """One page's link: its kind's marker name, its title, the artifact's URL and its commit.

    `qualifier` says which page of its kind it is, as "of the merged storm",
    or is empty. Once the artifact has expired, the page is found again from
    that commit by exactly one of `rebuild`, the command that writes it, and
    `committed`, the repo-relative file that holds it.
    """

    kind: str
    title: str
    url: str
    commit: str
    qualifier: str = ""
    rebuild: str = ""
    committed: str = ""

    def __post_init__(self) -> None:
        """Refuse a link that names both ways back to its page, or neither."""
        if bool(self.rebuild) == bool(self.committed):
            msg = f"the {self.title} link needs one of a rebuild command and a committed file"
            raise ValueError(msg)


def marker(kind: str) -> str:
    """Return the hidden line that opens the comment of this kind of page."""
    return MARKER.format(kind=kind)


def render(viewer: ViewerLink) -> str:
    """Return the comment's body: the marker, the link at its short commit, how to find it later."""
    commit = viewer.commit[:SHORT_COMMIT]
    title = f"**{viewer.title}** {viewer.qualifier}".rstrip()
    lines = [marker(viewer.kind), f"{title} at `{commit}`: [open the page]({viewer.url})", ""]
    if viewer.rebuild:
        lines += [
            f"{EXPIRY} check out `{commit}` and run, from the repository root:",
            "",
            "```",
            viewer.rebuild,
            "```",
        ]
    else:
        lines.append(f"{EXPIRY} open `{viewer.committed}` from a checkout of `{commit}`.")
    return "\n".join(lines) + "\n"


def post(pull: int, viewer: ViewerLink, github: GitHub) -> str:
    """Post the comment on the pull request, or edit the one CI posted; return what was done."""
    body = render(viewer)
    on = f"the {viewer.title} comment on #{pull}"
    earlier = _earlier(pull, viewer.kind, github)
    if earlier is None:
        github.comment(pull, body)
        return f"posted {on}"
    if earlier.body.replace("\r\n", "\n") == body:
        return f"{on} is current"
    github.edit_comment(earlier.id, body)
    return f"edited {on}"


def _earlier(pull: int, kind: str, github: GitHub) -> Comment | None:
    """Return the comment of this kind CI already posted on the pull request, or None.

    A comment someone else opened with the marker is not CI's, since its
    author could still edit the link it carries.
    """
    opening = marker(kind) + "\n"
    return next(
        (
            c
            for c in github.comments(pull)
            if c.author == CI_AUTHOR and c.body.replace("\r\n", "\n").startswith(opening)
        ),
        None,
    )
