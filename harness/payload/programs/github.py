"""The programs' one port for every GitHub and git effect (ADR-0032), and its `gh` adapter.

A program that reads or writes the tracker, or commits onto a branch it does
not check out, does so through `GitHub`: the open pull request of a branch,
the merge commits of the pull requests merged from it and those pull requests
themselves, every pull request merged into main and the one a commit merged,
a pull request's commits, the finished runs on a branch, the comments on an
issue or a pull request, a pull request's reviews and the comments made in
them, its review threads, a pull request by its number, the events on an issue, a comment posted
or edited, a label added, a ticket
assigned to whoever the port runs as or unassigned, an issue read, open or
closed, the open issues of a label, with or without the state the frontier
reads, an issue opened, an issue's body edited, a closed issue reopened, an
open one closed as not planned, the latest finished run of a workflow on main,
a parent's sub-issues read, a sub-issue added, put first among its parent's or after another,
an issue marked blocked by another, files committed onto a branch in one
commit and pushed to its remote tip, a branch pushed, a pull request opened or
its body edited.
Tests hand a program a recording fake of the
port, so every tracker-writing program is proved at its command line with no
live repository (seam C). `GhCli` is the
port on the real repository: each call one `gh` command, run where the
repository is checked out, so `{owner}/{repo}` is the checkout's own; a
branch is still written through `git`. Reading the work tree, a diff or a
commit is no effect, and stays in `git`.
"""

import json
import re
import shutil
import subprocess
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Protocol
from urllib.parse import quote

from payload.programs import git

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence
    from pathlib import Path

ISSUES = "repos/{owner}/{repo}/issues"
PULLS = "repos/{owner}/{repo}/pulls"
PULL_FIELDS = (
    "number,headRefName,baseRefName,body,closingIssuesReferences,url,createdAt,mergedAt,mergeCommit"
)
PULL_LIMIT = "1000"
# A closing keyword before an issue of the same repository, as GitHub reads one in a body.
CLOSING = re.compile(r"\b(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)\s*:?\s+#(\d+)\b", re.IGNORECASE)
# A pull request's review threads, each with its first comment, a page at a time.
THREADS = (
    "query($owner: String!, $repo: String!, $number: Int!, $endCursor: String) {"
    " repository(owner: $owner, name: $repo) { pullRequest(number: $number) {"
    " reviewThreads(first: 100, after: $endCursor) {"
    " pageInfo { hasNextPage endCursor }"
    " nodes { isOutdated path line originalLine comments(first: 1) {"
    " nodes { author { login } body createdAt originalCommit { oid } } } } } } } }"
)
# How often a branch write is built again on a newer remote tip before it gives up.
PUSH_ATTEMPTS = 5


class GitHubError(Exception):
    """A `gh` command failed or answered what the port cannot read; the message names it."""


@dataclass(frozen=True)
class PullRequest:
    """A pull request: its number, its branch, its body, the tickets it closes and its base.

    `base` is the branch it merges into: main, or a Translation branch for a re-fill;
    `url` its page on the forge, empty where none is known. `tickets` holds the
    issues GitHub links as closing and those the body names after a closing
    keyword, since GitHub links none for a pull request into a Translation branch.
    `opened_at` and `merged_at` are when it was opened and merged, in UTC as the
    tracker stamps them, and `merge_commit` the commit it merged as; each empty
    where it is not, or the read does not say.
    """

    number: int
    branch: str
    body: str
    tickets: tuple[int, ...] = ()
    base: str = "main"
    url: str = ""
    opened_at: str = ""
    merged_at: str = ""
    merge_commit: str = ""


@dataclass(frozen=True)
class PullCommit:
    """One commit of a pull request: its SHA, and when it was authored, in UTC as git stamps it."""

    sha: str
    authored_at: str


@dataclass(frozen=True)
class NewPullRequest:
    """A pull request to open: its branch, the branch it merges into, its title and its body."""

    branch: str
    base: str
    title: str
    body: str


@dataclass(frozen=True)
class Comment:
    """One comment on an issue or a pull request: its id, who posted it, its body, and when.

    `at` is when it was posted, in UTC as the tracker stamps it; empty where the read does not say.
    """

    id: int
    author: str
    body: str
    at: str = ""


@dataclass(frozen=True)
class Issue:
    """An issue, never a pull request: its number, its title and its body.

    `url` is its page on the forge, empty where none is known; `closed` is set
    for an issue closed on the tracker, and `not_planned` for one closed as not
    planned rather than completed; `closed_by` is who closed it, empty while
    it is open or where the read does not say. `opened_at` and `closed_at` are
    when it was opened and last closed, in UTC as the tracker stamps them, each
    empty where it is not or the read does not say.
    """

    number: int
    title: str
    body: str
    url: str = ""
    closed: bool = False
    not_planned: bool = False
    closed_by: str = ""
    opened_at: str = ""
    closed_at: str = ""


@dataclass(frozen=True)
class ReviewThread:
    """A review thread on a pull request, as its first comment opened it.

    `line` is the line of `path` it is on, in the commit it was made on,
    `commit`, None for a thread on the whole file; `outdated` is set once the
    lines it is on changed since. `at` is when it opened, in UTC as the tracker
    stamps it; `commit` empty where the read does not say.
    """

    path: str
    line: int | None
    author: str
    body: str
    at: str
    commit: str
    outdated: bool = False


@dataclass(frozen=True)
class IssueEvent:
    """One event on an issue: what happened, when, in UTC as the tracker stamps it, and its label.

    `kind` is the tracker's name for it, `unlabeled` or `reopened`; `label`
    names the label a label event moved, empty for any other.
    """

    kind: str
    at: str
    label: str = ""


@dataclass(frozen=True)
class WorkflowRun:
    """A finished run of a workflow: the commit it ran on, and whether it succeeded or failed.

    A run that neither succeeded nor failed was cancelled or skipped.
    """

    commit: str
    succeeded: bool
    failed: bool = False


@dataclass(frozen=True)
class TrackedIssue:
    """An open issue with the state the frontier reads: its labels, its assignment, its blockers.

    `labels` are sorted by name; `blocked` holds while an open issue blocks it.
    """

    number: int
    title: str
    body: str
    labels: tuple[str, ...]
    assigned: bool
    blocked: bool


@dataclass(frozen=True)
class Label:
    """A label by name, with the colour and description it is created with when absent."""

    name: str
    color: str
    description: str


class GitHub(Protocol):
    """Every GitHub and git effect a program has, and the tracker reads they depend on."""

    def open_pull_request(self, branch: str) -> PullRequest | None:
        """Return the branch's open pull request, or None when it has none."""
        ...

    def merge_commits(self, branch: str) -> tuple[str, ...]:
        """Return the merge commit of each pull request the branch merged into main, oldest first.

        A branch reused for a later pull request, as a reopened storm's is, has one per merge.
        """
        ...

    def merged_pull_requests(self, branch: str) -> tuple[PullRequest, ...]:
        """Return each pull request the branch merged into main, oldest first."""
        ...

    def merged_into_main(self) -> tuple[PullRequest, ...]:
        """Return the pull requests merged into main, oldest first, each with its merge commit.

        The `gh` adapter reads up to its listing limit, as for every listing it makes.
        """
        ...

    def merged_by(self, commit: str) -> PullRequest | None:
        """Return the pull request whose merge commit is `commit`; None for any other commit."""
        ...

    def pull_commits(self, number: int) -> tuple[PullCommit, ...]:
        """Return the pull request's commits, oldest first."""
        ...

    def branch_runs(self, branch: str) -> tuple[WorkflowRun, ...]:
        """Return every finished workflow run on the branch, of every workflow."""
        ...

    def pull_requests(self, ticket: int) -> tuple[PullRequest, ...]:
        """Return every pull request, open or closed, that closes the ticket, oldest first."""
        ...

    def comments(self, number: int) -> tuple[Comment, ...]:
        """Return every comment on the issue or pull request, oldest first."""
        ...

    def pull_request(self, number: int) -> PullRequest:
        """Return the pull request with this number, open or not."""
        ...

    def events(self, number: int) -> tuple[IssueEvent, ...]:
        """Return each event on the issue, oldest first."""
        ...

    def reviews(self, number: int) -> tuple[Comment, ...]:
        """Return each review of the pull request that says something, oldest first."""
        ...

    def review_comments(self, number: int) -> tuple[Comment, ...]:
        """Return each comment made in a review of the pull request, on its lines, oldest first."""
        ...

    def review_threads(self, number: int) -> tuple[ReviewThread, ...]:
        """Return each review thread of the pull request, oldest first, every page read."""
        ...

    def comment(self, number: int, body: str) -> None:
        """Post a comment on the issue or pull request."""
        ...

    def edit_comment(self, comment: int, body: str) -> None:
        """Replace the body of the comment with this id."""
        ...

    def add_label(self, number: int, label: Label) -> None:
        """Add the label to the issue, creating it in the repository when absent."""
        ...

    def labels(self, number: int) -> tuple[str, ...]:
        """Return the name of every label on the issue, sorted."""
        ...

    def unassign(self, number: int) -> None:
        """Remove every assignee of the issue."""
        ...

    def assign_to_self(self, number: int) -> None:
        """Assign the issue to whoever the port runs as, taking it off the frontier."""
        ...

    def read_issue(self, number: int) -> Issue:
        """Return the issue with this number: its title and its body."""
        ...

    def open_issues(self, label: str) -> tuple[Issue, ...]:
        """Return every open issue carrying the label, oldest first."""
        ...

    def tracked_issues(self, label: str) -> tuple[TrackedIssue, ...]:
        """Return every open issue carrying the label, oldest first, with its tracked state."""
        ...

    def open_issue(self, title: str, body: str, label: Label) -> int:
        """Open an issue with the title and body, labelled; return its number."""
        ...

    def edit_issue(self, number: int, body: str) -> None:
        """Replace the body of the issue."""
        ...

    def reopen_issue(self, number: int) -> None:
        """Reopen the closed issue."""
        ...

    def close_as_not_planned(self, number: int) -> None:
        """Close the open issue as not planned."""
        ...

    def latest_run(self, workflow: str) -> WorkflowRun | None:
        """Return the latest finished run on main of the workflow file, or None before the first."""
        ...

    def add_sub_issue(self, parent: int, child: int) -> None:
        """Add the child issue as the last sub-issue of the parent."""
        ...

    def put_sub_issue_first(self, parent: int, child: int) -> None:
        """Move the parent's sub-issue `child` before every other, first in the parent's order."""
        ...

    def put_sub_issue_after(self, parent: int, child: int, after: int) -> None:
        """Move the parent's sub-issue `child` to just after its sub-issue `after`."""
        ...

    def sub_issues(self, parent: int) -> tuple[Issue, ...]:
        """Return every sub-issue of the parent, open or closed, in the parent's order."""
        ...

    def add_blocked_by(self, number: int, blocker: int) -> None:
        """Mark the issue blocked by the blocker, the tracker's own dependency between the two."""
        ...

    def write_to_branch(self, branch: str, files: Sequence[git.BranchFile]) -> str:
        """Commit the files onto the branch in one commit, without a checkout; return it.

        Where the repository has a remote, the commit lands on the remote's tip
        of the branch and is pushed, again on a newer tip if another writer
        pushed first.
        """
        ...

    def push(self, branch: str) -> None:
        """Push the branch to the repository's remote."""
        ...

    def create_pull_request(self, pull: NewPullRequest) -> int:
        """Open the pull request; return its number."""
        ...

    def edit_pull_request(self, number: int, body: str) -> None:
        """Replace the body of the pull request."""
        ...


type GhRunner = Callable[[Sequence[str], bytes], bytes]


def run_gh(root: Path, arguments: Sequence[str], stdin: bytes) -> bytes:
    """Run `gh` at `root` with the arguments and stdin; return its stdout, or raise naming it.

    `gh` reads the repository, and `{owner}/{repo}` in an API path, from the checkout at `root`.
    """
    gh = shutil.which("gh")
    if gh is None:
        msg = "gh is not on PATH"
        raise GitHubError(msg)
    completed = subprocess.run(  # noqa: S603 - gh, arguments built here
        [gh, *arguments], cwd=root, input=stdin, capture_output=True, check=False
    )
    if completed.returncode:
        output = completed.stderr.decode("utf-8", errors="replace")
        msg = f"gh {' '.join(arguments)} failed:\n{output}"
        raise GitHubError(msg)
    return completed.stdout


class GhCli:
    """The port on the repository checked out at `root`, through the `gh` command line.

    `run` runs one `gh` command; a test passes its own to read the commands sent.
    """

    def __init__(self, root: Path, run: GhRunner | None = None) -> None:
        """Hold the checkout's root and how a `gh` command is run there."""
        self.root = root
        self.run = run or self._in_root

    def _in_root(self, arguments: Sequence[str], stdin: bytes) -> bytes:
        return run_gh(self.root, arguments, stdin)

    def open_pull_request(self, branch: str) -> PullRequest | None:
        """Return the branch's open pull request, or None when it has none."""
        output = self.run(
            ["pr", "list", "--head", branch, "--state", "open", "--json", PULL_FIELDS], b""
        )
        pulls = _typed("the open pull requests", output, _pulls)
        return pulls[0] if pulls else None

    def merge_commits(self, branch: str) -> tuple[str, ...]:
        """Return the merge commit of each pull request the branch merged into main, oldest first.

        A branch reused for a later pull request, as a reopened storm's is, has one per merge.
        """
        arguments = ["pr", "list", "--head", branch, "--base", git.MAIN, "--state", "merged"]
        listing = [*arguments, "--limit", PULL_LIMIT, "--json", "number,mergeCommit"]
        output = self.run(listing, b"")
        return _typed(f"the merged pull requests of {branch}", output, _merge_commits)

    def merged_pull_requests(self, branch: str) -> tuple[PullRequest, ...]:
        """Return each pull request the branch merged into main, oldest first."""
        arguments = ["pr", "list", "--head", branch, "--base", git.MAIN, "--state", "merged"]
        output = self.run([*arguments, "--limit", PULL_LIMIT, "--json", PULL_FIELDS], b"")
        pulls = _typed(f"the merged pull requests of {branch}", output, _pulls)
        return tuple(sorted(pulls, key=lambda pull: pull.number))

    def merged_into_main(self) -> tuple[PullRequest, ...]:
        """Return every pull request merged into main, up to `PULL_LIMIT`, oldest first."""
        arguments = ["pr", "list", "--base", git.MAIN, "--state", "merged"]
        output = self.run([*arguments, "--limit", PULL_LIMIT, "--json", PULL_FIELDS], b"")
        pulls = _typed("the pull requests merged into main", output, _pulls)
        return tuple(sorted(pulls, key=lambda pull: pull.number))

    def merged_by(self, commit: str) -> PullRequest | None:
        """Return the pull request whose merge commit is `commit`, or None when none is.

        GitHub links a commit to every pull request that holds it; only the one
        it merged as names it as its merge commit.
        """
        output = self.run(["api", f"repos/{{owner}}/{{repo}}/commits/{commit}/pulls"], b"")
        numbers = _typed(f"the pull requests of {commit}", output, _merged_as(commit))
        return self.pull_request(numbers[0]) if numbers else None

    def pull_commits(self, number: int) -> tuple[PullCommit, ...]:
        """Return the pull request's commits, oldest first, as `gh` lists them."""
        output = self.run(["pr", "view", str(number), "--json", "commits"], b"")
        return _typed(f"the commits of #{number}", output, _pull_commits)

    def branch_runs(self, branch: str) -> tuple[WorkflowRun, ...]:
        """Return every finished run on the branch, up to `PULL_LIMIT`, of every workflow."""
        arguments = ["run", "list", "--branch", branch, "--status", "completed"]
        output = self.run([*arguments, "--limit", PULL_LIMIT, "--json", "headSha,conclusion"], b"")
        return _typed(f"the runs on {branch}", output, _runs)

    def pull_requests(self, ticket: int) -> tuple[PullRequest, ...]:
        """Return every pull request, open or closed, that closes the ticket, oldest first.

        Every pull request of the repository, up to `PULL_LIMIT`, is read and kept
        when the ticket is among those it closes, a link set in the body or by hand.
        """
        output = self.run(
            ["pr", "list", "--state", "all", "--limit", PULL_LIMIT, "--json", PULL_FIELDS], b""
        )
        pulls = _typed("the pull requests", output, _pulls)
        return tuple(sorted((p for p in pulls if ticket in p.tickets), key=lambda p: p.number))

    def comments(self, number: int) -> tuple[Comment, ...]:
        """Return every comment on the issue or pull request, oldest first, every page read."""
        output = self.run(["api", "--paginate", "--slurp", f"{ISSUES}/{number}/comments"], b"")
        return _typed(f"the comments on #{number}", output, _comments)

    def pull_request(self, number: int) -> PullRequest:
        """Return the pull request with this number, open or not."""
        output = self.run(["pr", "view", str(number), "--json", PULL_FIELDS], b"")
        [pull] = _typed(f"pull request #{number}", output, lambda found: _pulls([found]))
        return pull

    def events(self, number: int) -> tuple[IssueEvent, ...]:
        """Return each event on the issue, oldest first, every page read."""
        output = self.run(["api", "--paginate", "--slurp", f"{ISSUES}/{number}/events"], b"")
        return _typed(f"the events of #{number}", output, _events)

    def reviews(self, number: int) -> tuple[Comment, ...]:
        """Return each review of the pull request that says something, oldest first, every page."""
        output = self.run(["api", "--paginate", "--slurp", f"{PULLS}/{number}/reviews"], b"")
        return _typed(f"the reviews of #{number}", output, _reviews)

    def review_comments(self, number: int) -> tuple[Comment, ...]:
        """Return each comment made in a review of the pull request, oldest first, every page."""
        output = self.run(["api", "--paginate", "--slurp", f"{PULLS}/{number}/comments"], b"")
        return _typed(f"the review comments on #{number}", output, _comments)

    def review_threads(self, number: int) -> tuple[ReviewThread, ...]:
        """Return each review thread of the pull request, oldest first, every page read."""
        arguments = ["api", "graphql", "--paginate", "--slurp", "-F", "owner={owner}"]
        arguments += ["-F", "repo={repo}", "-F", f"number={number}", "-f", f"query={THREADS}"]
        output = self.run(arguments, b"")
        return _typed(f"the review threads of #{number}", output, _threads)

    def comment(self, number: int, body: str) -> None:
        """Post a comment on the issue or pull request."""
        self._send("POST", f"{ISSUES}/{number}/comments", {"body": body})

    def edit_comment(self, comment: int, body: str) -> None:
        """Replace the body of the comment with this id."""
        self._send("PATCH", f"{ISSUES}/comments/{comment}", {"body": body})

    def add_label(self, number: int, label: Label) -> None:
        """Add the label to the issue, creating or updating it in the repository first."""
        self._create_label(label)
        self._send("POST", f"{ISSUES}/{number}/labels", {"labels": [label.name]})

    def labels(self, number: int) -> tuple[str, ...]:
        """Return the name of every label on the issue, sorted."""
        output = self.run(["api", f"{ISSUES}/{number}"], b"")
        return _typed(f"issue #{number}", output, lambda issue: _names(issue["labels"], "name"))

    def unassign(self, number: int) -> None:
        """Remove every assignee of the issue; an issue with none is left as it is."""
        output = self.run(["api", f"{ISSUES}/{number}"], b"")
        logins = _typed(
            f"issue #{number}", output, lambda issue: _names(issue["assignees"], "login")
        )
        if logins:
            self._send("DELETE", f"{ISSUES}/{number}/assignees", {"assignees": logins})

    def assign_to_self(self, number: int) -> None:
        """Assign the issue to the user `gh` is logged in as."""
        self.run(["issue", "edit", str(number), "--add-assignee", "@me"], b"")

    def read_issue(self, number: int) -> Issue:
        """Return the issue with this number, an empty body read as empty."""
        output = self.run(["api", f"{ISSUES}/{number}"], b"")
        return _typed(f"issue #{number}", output, _issue)

    def open_issues(self, label: str) -> tuple[Issue, ...]:
        """Return every open issue carrying the label, oldest first, every page read.

        The issues endpoint lists pull requests too; each is left out.
        """
        return _typed(f"the open issues labelled {label}", self._labelled(label), _issues)

    def tracked_issues(self, label: str) -> tuple[TrackedIssue, ...]:
        """Return every open issue carrying the label, oldest first, every page read.

        An issue is blocked while the tracker counts an open issue blocking it,
        `blocked_by` of its dependency summary; one with no summary is blocked by none.
        """
        output = self._labelled(label)
        return _typed(f"the open issues labelled {label}", output, _tracked_issues)

    def _labelled(self, label: str) -> bytes:
        query = f"state=open&labels={quote(label, safe='')}&per_page=100"
        return self.run(["api", "--paginate", "--slurp", f"{ISSUES}?{query}"], b"")

    def open_issue(self, title: str, body: str, label: Label) -> int:
        """Open an issue with the title and body, the label created first; return its number."""
        self._create_label(label)
        document = {"title": title, "body": body, "labels": [label.name]}
        output = self._send("POST", ISSUES, document)
        return _typed(f"the issue opened as {title!r}", output, lambda issue: int(issue["number"]))

    def edit_issue(self, number: int, body: str) -> None:
        """Replace the body of the issue."""
        self._send("PATCH", f"{ISSUES}/{number}", {"body": body})

    def reopen_issue(self, number: int) -> None:
        """Reopen the closed issue."""
        self._send("PATCH", f"{ISSUES}/{number}", {"state": "open"})

    def close_as_not_planned(self, number: int) -> None:
        """Close the open issue as not planned."""
        document = {"state": "closed", "state_reason": "not_planned"}
        self._send("PATCH", f"{ISSUES}/{number}", document)

    def latest_run(self, workflow: str) -> WorkflowRun | None:
        """Return the latest finished run on main of the workflow file, or None before the first."""
        output = self.run(
            [
                "run",
                "list",
                "--workflow",
                workflow,
                "--branch",
                "main",
                "--status",
                "completed",
                "--limit",
                "1",
                "--json",
                "headSha,conclusion",
            ],
            b"",
        )
        runs = _typed(f"the runs of {workflow} on main", output, _runs)
        return runs[0] if runs else None

    def add_sub_issue(self, parent: int, child: int) -> None:
        """Add the child as the parent's last sub-issue, by the child's database id."""
        output = self.run(["api", f"{ISSUES}/{child}"], b"")
        child_id = _typed(f"issue #{child}", output, lambda issue: int(issue["id"]))
        self._send("POST", f"{ISSUES}/{parent}/sub_issues", {"sub_issue_id": child_id})

    def put_sub_issue_first(self, parent: int, child: int) -> None:
        """Move `child` before the parent's first sub-issue; one already first is left as it is.

        Raises:
            GitHubError: `child` is no sub-issue of the parent.
        """
        output = self.run(["api", "--paginate", "--slurp", f"{ISSUES}/{parent}/sub_issues"], b"")
        ids = _typed(f"the sub-issues of #{parent}", output, _ids)
        if child not in ids:
            msg = f"#{child} is no sub-issue of #{parent}"
            raise GitHubError(msg)
        first = next(iter(ids))
        if first != child:
            document = {"sub_issue_id": ids[child], "before_id": ids[first]}
            self._send("PATCH", f"{ISSUES}/{parent}/sub_issues/priority", document)

    def put_sub_issue_after(self, parent: int, child: int, after: int) -> None:
        """Move `child` to just after `after`; one already there is left as it is.

        Raises:
            GitHubError: `child` or `after` is no sub-issue of the parent.
        """
        output = self.run(["api", "--paginate", "--slurp", f"{ISSUES}/{parent}/sub_issues"], b"")
        ids = _typed(f"the sub-issues of #{parent}", output, _ids)
        for number in (child, after):
            if number not in ids:
                msg = f"#{number} is no sub-issue of #{parent}"
                raise GitHubError(msg)
        order = list(ids)
        if order.index(child) != order.index(after) + 1:
            document = {"sub_issue_id": ids[child], "after_id": ids[after]}
            self._send("PATCH", f"{ISSUES}/{parent}/sub_issues/priority", document)

    def sub_issues(self, parent: int) -> tuple[Issue, ...]:
        """Return every sub-issue of the parent, open or closed, in its order, every page read."""
        output = self.run(["api", "--paginate", "--slurp", f"{ISSUES}/{parent}/sub_issues"], b"")
        return _typed(
            f"the sub-issues of #{parent}",
            output,
            lambda pages: tuple(_issue(item) for page in pages for item in page),
        )

    def add_blocked_by(self, number: int, blocker: int) -> None:
        """Mark the issue blocked by the blocker, by the blocker's database id."""
        output = self.run(["api", f"{ISSUES}/{blocker}"], b"")
        blocker_id = _typed(f"issue #{blocker}", output, lambda issue: int(issue["id"]))
        self._send("POST", f"{ISSUES}/{number}/dependencies/blocked_by", {"issue_id": blocker_id})

    def write_to_branch(self, branch: str, files: Sequence[git.BranchFile]) -> str:
        """Commit the files onto the branch in one commit, without a checkout; return it.

        A checkout with the remote `origin` builds the commit on the remote's
        tip and pushes it, building it again on the newer tip when another
        writer's push came first or the fetch failed, up to `PUSH_ATTEMPTS`
        times; one with no remote, a scratch repository, keeps the branch local.

        Raises:
            GitHubError: every attempt failed; the message holds git's last refusal.
        """
        if not git.has_origin(self.root):
            return git.write_to_branch(self.root, branch, files)
        refusal = ""
        for _attempt in range(PUSH_ATTEMPTS):
            try:
                git.fetch_branch(self.root, branch)
                commit = git.write_to_branch(self.root, branch, files)
                git.push(self.root, branch)
            except git.GitError as refused:
                refusal = str(refused)
            else:
                return commit
        msg = f"{branch} was not pushed in {PUSH_ATTEMPTS} attempts: {refusal}"
        raise GitHubError(msg)

    def push(self, branch: str) -> None:
        """Push the branch of the checkout to its remote, through git."""
        git.push(self.root, branch)

    def create_pull_request(self, pull: NewPullRequest) -> int:
        """Open the pull request; return its number."""
        document = {"head": pull.branch, "base": pull.base, "title": pull.title, "body": pull.body}
        output = self._send("POST", PULLS, document)
        return _typed(
            f"the pull request of {pull.branch}", output, lambda made: int(made["number"])
        )

    def edit_pull_request(self, number: int, body: str) -> None:
        """Replace the body of the pull request."""
        self._send("PATCH", f"{PULLS}/{number}", {"body": body})

    def _create_label(self, label: Label) -> None:
        self.run(
            [
                "label",
                "create",
                label.name,
                "--color",
                label.color,
                "--description",
                label.description,
                "--force",
            ],
            b"",
        )

    def _send(self, method: str, endpoint: str, document: dict[str, Any]) -> bytes:
        payload = json.dumps(document, sort_keys=True).encode("utf-8")
        return self.run(["api", "--method", method, endpoint, "--input", "-"], payload)


def _typed[T](what: str, output: bytes, read: Callable[[Any], T]) -> T:
    """Return `gh`'s JSON answer about `what`, read into a type, or raise naming what failed."""
    try:
        document = json.loads(output.decode("utf-8"))
    except json.JSONDecodeError as broken:
        msg = f"gh answered {what} with what is not JSON: {output[:200]!r}"
        raise GitHubError(msg) from broken
    try:
        return read(document)
    except (KeyError, TypeError, IndexError) as broken:
        msg = f"gh answered {what} in a shape the port cannot read: {broken!r}"
        raise GitHubError(msg) from broken


def closing_tickets(body: str) -> frozenset[int]:
    """Return each issue of this repository the body names after a closing keyword.

    `Closes #12`, `fixes: #3` and the like; an issue of another repository is left out.
    """
    return frozenset(int(number) for number in CLOSING.findall(body))


def _pulls(found: list[dict[str, Any]]) -> tuple[PullRequest, ...]:
    return tuple(
        PullRequest(
            pull["number"],
            pull["headRefName"],
            pull["body"],
            tuple(
                sorted(
                    {issue["number"] for issue in pull["closingIssuesReferences"]}
                    | closing_tickets(pull["body"] or "")
                )
            ),
            pull["baseRefName"],
            pull["url"],
            pull.get("createdAt") or "",
            pull.get("mergedAt") or "",
            (pull.get("mergeCommit") or {}).get("oid", ""),
        )
        for pull in found
    )


def _merged_as(commit: str) -> Callable[[list[dict[str, Any]]], tuple[int, ...]]:
    def numbers(found: list[dict[str, Any]]) -> tuple[int, ...]:
        return tuple(int(pull["number"]) for pull in found if pull["merge_commit_sha"] == commit)

    return numbers


def _pull_commits(found: dict[str, Any]) -> tuple[PullCommit, ...]:
    return tuple(PullCommit(item["oid"], item["authoredDate"]) for item in found["commits"])


def _merge_commits(found: list[dict[str, Any]]) -> tuple[str, ...]:
    return tuple(
        str(pull["mergeCommit"]["oid"]) for pull in sorted(found, key=lambda p: p["number"])
    )


def _comments(pages: list[list[dict[str, Any]]]) -> tuple[Comment, ...]:
    return tuple(
        Comment(item["id"], item["user"]["login"], item["body"], item.get("created_at") or "")
        for page in pages
        for item in page
    )


def _reviews(pages: list[list[dict[str, Any]]]) -> tuple[Comment, ...]:
    return tuple(
        Comment(item["id"], item["user"]["login"], item["body"], item.get("submitted_at") or "")
        for page in pages
        for item in page
        if item["body"]
    )


def _threads(pages: list[dict[str, Any]]) -> tuple[ReviewThread, ...]:
    nodes = (
        node
        for page in pages
        for node in page["data"]["repository"]["pullRequest"]["reviewThreads"]["nodes"]
    )
    return tuple(_thread(node) for node in nodes if node["comments"]["nodes"])


def _thread(node: dict[str, Any]) -> ReviewThread:
    [first] = node["comments"]["nodes"]
    line = node["line"] if node["line"] is not None else node["originalLine"]
    return ReviewThread(
        node["path"],
        line,
        (first.get("author") or {}).get("login", ""),
        first["body"],
        first["createdAt"],
        (first.get("originalCommit") or {}).get("oid", ""),
        outdated=bool(node["isOutdated"]),
    )


def _events(pages: list[list[dict[str, Any]]]) -> tuple[IssueEvent, ...]:
    return tuple(
        IssueEvent(item["event"], item["created_at"], (item.get("label") or {}).get("name", ""))
        for page in pages
        for item in page
    )


def _issue(item: dict[str, Any]) -> Issue:
    return Issue(
        item["number"],
        item["title"],
        item["body"] or "",
        item.get("html_url", ""),
        closed=item.get("state") == "closed",
        not_planned=item.get("state_reason") == "not_planned",
        closed_by=(item.get("closed_by") or {}).get("login", ""),
        opened_at=item.get("created_at") or "",
        closed_at=item.get("closed_at") or "",
    )


def _runs(found: list[dict[str, Any]]) -> tuple[WorkflowRun, ...]:
    return tuple(
        WorkflowRun(
            run["headSha"], run["conclusion"] == "success", failed=run["conclusion"] == "failure"
        )
        for run in found
    )


def _issue_items(pages: list[list[dict[str, Any]]]) -> list[dict[str, Any]]:
    """Return every issue on the pages, never a pull request, oldest first."""
    items = (item for page in pages for item in page if "pull_request" not in item)
    return sorted(items, key=lambda item: int(item["number"]))


def _issues(pages: list[list[dict[str, Any]]]) -> tuple[Issue, ...]:
    return tuple(_issue(item) for item in _issue_items(pages))


def _tracked_issues(pages: list[list[dict[str, Any]]]) -> tuple[TrackedIssue, ...]:
    return tuple(
        TrackedIssue(
            item["number"],
            item["title"],
            item["body"] or "",
            _names(item["labels"], "name"),
            assigned=bool(item["assignees"]),
            blocked=int(item.get("issue_dependencies_summary", {}).get("blocked_by", 0)) > 0,
        )
        for item in _issue_items(pages)
    )


def _ids(pages: list[list[dict[str, Any]]]) -> dict[int, int]:
    """Return each sub-issue's database id by its number, in the parent's order."""
    return {int(item["number"]): int(item["id"]) for page in pages for item in page}


def _names(items: list[dict[str, Any]], key: str) -> tuple[str, ...]:
    return tuple(sorted(item[key] for item in items))
