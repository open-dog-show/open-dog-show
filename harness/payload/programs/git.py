"""The programs' door to git: commits, a diff's paths and lines, a file, a branch written.

Every git subprocess sits here. A branch is written through a private index
with plumbing commands, never a checkout, so writing a Scoreboard record leaves
the work tree and the current branch as they were. The identity and settings a
commit needs are passed per command, so no user's git config changes what a
program writes. Each command finds its repository from the folder it runs in
alone, without the variables git itself drops before it runs a command in
another repository (`git rev-parse --local-env-vars`): git sets GIT_DIR for a
hook in a linked worktree, and a command run from a folder below the work
tree's top would take that folder for the top.
"""

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Mapping, Sequence

REMOTE = "origin/"
MAIN = "main"
SETTINGS = (
    "-c",
    "user.name=harness",
    "-c",
    "user.email=harness@users.noreply.github.com",
    "-c",
    "core.autocrlf=false",
    "-c",
    "commit.gpgsign=false",
)
# The variables tied to one repository, as `git rev-parse --local-env-vars` lists them.
LOCATORS = frozenset(
    {
        "GIT_ALTERNATE_OBJECT_DIRECTORIES",
        "GIT_COMMON_DIR",
        "GIT_CONFIG",
        "GIT_CONFIG_COUNT",
        "GIT_CONFIG_PARAMETERS",
        "GIT_DIR",
        "GIT_GRAFT_FILE",
        "GIT_IMPLICIT_WORK_TREE",
        "GIT_INDEX_FILE",
        "GIT_NO_REPLACE_OBJECTS",
        "GIT_OBJECT_DIRECTORY",
        "GIT_PREFIX",
        "GIT_REPLACE_REF_BASE",
        "GIT_SHALLOW_FILE",
        "GIT_WORK_TREE",
    }
)


# Git's short status opens each entry with two state letters, then a space.
STATUS_WIDTH = 2
# A zero-context hunk's header: `@@ -12,3 +12,4 @@`, its new side's start and line count.
HUNK_HEADER = re.compile(r"@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")
# A file's section in a diff opens so, and without path prefixes names its new side so before
# its first hunk; a deletion's is null.
DIFF_GIT, NEW_FILE, DELETED = "diff --git ", "+++ ", "/dev/null"
# A trailer listing ends each value with the unit separator and each commit with the record one.
VALUE_END, COMMIT_END = "\x1f", "\x1e"


class GitError(Exception):
    """A git command failed; the message names the command and what git printed."""


@dataclass(frozen=True)
class BranchFile:
    """One file to commit onto a branch: its path in the branch's tree and its bytes."""

    path: str
    content: bytes


@dataclass(frozen=True)
class LineEndings:
    """A path's line-ending attributes as git resolves them from `.gitattributes`.

    Each value is git's own: `set`, `unset`, `unspecified`, or the value given,
    such as `lf` for `eol`.
    """

    text: str
    eol: str

    @property
    def forced_lf(self) -> bool:
        """Whether git stores and checks the path out as LF on every platform."""
        return self.eol == "lf" and self.text != "unset"


@dataclass(frozen=True)
class _Input:
    """What a git command reads besides its arguments: stdin, and environment over the process's."""

    stdin: bytes = b""
    env: Mapping[str, str] | None = None


def init(root: Path) -> None:
    """Make `root` a new repository whose first branch is `main`."""
    _git(root, ["init", "--quiet", "--initial-branch=main"])


def commit_all(root: Path, message: str) -> str:
    """Commit every change in the work tree, ignored files aside; return the commit."""
    _git(root, ["add", "--all"])
    _git(root, ["commit", "--quiet", "--allow-empty", "--message", message])
    return head(root)


def reset_hard(root: Path, commit: str) -> None:
    """Move the checked-out branch to `commit` and make the work tree match it."""
    _git(root, ["reset", "--quiet", "--hard", commit])


def switch(root: Path, branch: str) -> None:
    """Check out the existing `branch` at `root`."""
    _git(root, ["switch", "--quiet", branch])


def switch_new(root: Path, branch: str, start: str = "HEAD") -> None:
    """Start `branch` at `start`, the commit checked out at `root` unless given, and check it out.

    The new branch tracks nothing, even when `start` is a remote's branch.
    """
    _git(root, ["switch", "--quiet", "--no-track", "--create", branch, start])


def delete_branch(root: Path, branch: str) -> None:
    """Delete the local `branch`, merged or not; it must not be the one checked out."""
    _git(root, ["branch", "--quiet", "--delete", "--force", branch])


def has_branch(root: Path, branch: str) -> bool:
    """Whether the repository at `root` holds a local branch named `branch`."""
    return _tip(root, branch) is not None


def head(root: Path) -> str:
    """Return the full SHA of the commit checked out at `root`."""
    return _text(_git(root, ["rev-parse", "HEAD"]))


def toplevel(root: Path) -> Path | None:
    """Return the root of the work tree `root` is in, or None when it is in none."""
    completed = _run(root, ["rev-parse", "--show-toplevel"], _Input())
    return Path(_text(completed.stdout)) if completed.returncode == 0 else None


def folder_in_work_tree(home: Path) -> str | None:
    """Return `home`'s path from the root of its work tree, empty at the root.

    None when `home` is in no work tree, or when git places it outside its own
    work tree, as a substituted drive can.
    """
    top = toplevel(home)
    if top is None or not home.resolve().is_relative_to(top.resolve()):
        return None
    folder = home.resolve().relative_to(top.resolve()).as_posix()
    return "" if folder == "." else folder


def tracked(root: Path, pattern: str) -> tuple[str, ...]:
    """Return every tracked path under `root` matching the glob `pattern`, relative to `root`."""
    names = _git(root, ["ls-files", "-z", "--", f":(glob){pattern}"])
    return tuple(sorted(name for name in names.decode("utf-8").split("\0") if name))


def tracked_at(root: Path, revision: str, pattern: str) -> tuple[str, ...]:
    """Return every path `revision` tracks under `root` matching the glob `pattern`, sorted.

    `**` matches any depth, none included, as `tracked` reads it.
    """
    names = _git(root, ["ls-tree", "-r", "--name-only", "-z", revision])
    paths = (name for name in names.decode("utf-8").split("\0") if name)
    return tuple(sorted(path for path in paths if PurePosixPath(path).full_match(pattern)))


def changed_paths(root: Path, base: str, tip: str) -> tuple[str, ...]:
    """Return every path added, edited or deleted from `base` to `tip`, relative to `root`."""
    names = _git(root, ["diff", "--name-only", "--no-renames", "--relative", base, tip])
    return tuple(sorted(names.decode("utf-8").splitlines()))


def own_changed_paths(root: Path, base: str, tip: str) -> tuple[str, ...]:
    """Return every path the branch's own commits from `base` to `tip` changed, from `root`.

    Its own commits are the first-parent ones that are not merges, so a change
    a merge brought in, another branch's work, is not among them.
    """
    names = _git(
        root,
        [
            "log",
            "--first-parent",
            "--no-merges",
            "--no-renames",
            "--relative",
            "--format=",
            "--name-only",
            f"{base}..{tip}",
        ],
    )
    return tuple(sorted({name for name in names.decode("utf-8").splitlines() if name}))


def last_own_commit(root: Path, revisions: str, path: str) -> str | None:
    """Return the last of the branch's own commits in the range `revisions` to touch `path`.

    Its own commits are those `own_changed_paths` reads, so a merge that
    changed `path` since is passed over; None when no own commit touched it.
    `path` is read literally, never as a glob.
    """
    found = _git(
        root,
        [
            "log",
            "--first-parent",
            "--no-merges",
            "-1",
            "--format=%H",
            revisions,
            "--",
            f":(literal){path}",
        ],
    )
    return _text(found) or None


def merges(root: Path, base: str, tip: str) -> tuple[tuple[str, str], ...]:
    """Return each merge on the branch's own line from `base` to `tip`, oldest first.

    Each is its first parent, the branch merged into, and its second, the side merged in.
    """
    lines = _text(
        _git(
            root,
            ["log", "--first-parent", "--merges", "--reverse", "--format=%P", f"{base}..{tip}"],
        )
    ).splitlines()
    return tuple((parents[0], parents[1]) for line in lines if len(parents := line.split()) > 1)


def first_parent_line(root: Path, base: str, tip: str) -> tuple[str, ...]:
    """Return each commit on the branch's own line from `base` to `tip`, oldest first.

    A merge is one commit here, its side's commits left out.
    """
    lines = _git(root, ["log", "--first-parent", "--reverse", "--format=%H", f"{base}..{tip}"])
    return tuple(_text(lines).split())


def trailer_values(root: Path, key: str, revisions: str) -> tuple[str, ...]:
    """Return the value of every `key` trailer on the commits `revisions` names, newest first.

    Git parses the trailers, so a `key:` line outside a message's closing trailer
    block is none, and a value folded over lines reads as one line.
    """
    value_end, commit_end = (f"%x{ord(end):02x}" for end in (VALUE_END, COMMIT_END))
    listing = f"--format=%(trailers:key={key},valueonly,unfold,separator={value_end}){commit_end}"
    output = _git(root, ["log", listing, revisions]).decode("utf-8")
    return tuple(
        value.strip()
        for commit in output.split(COMMIT_END)
        for value in commit.split(VALUE_END)
        if value.strip()
    )


@dataclass(frozen=True)
class Trailered:
    """One commit, its subject line, and the values of one trailer on it, none empty."""

    commit: str
    subject: str
    values: tuple[str, ...]


def commit_trailers(root: Path, key: str, revisions: str) -> tuple[Trailered, ...]:
    """Return each commit `revisions` names, merges among them, oldest first, with its `key` values.

    The values are read as `trailer_values` reads them; an empty one is left out.
    """
    value_end, commit_end = (f"%x{ord(end):02x}" for end in (VALUE_END, COMMIT_END))
    trailers = f"%(trailers:key={key},valueonly,unfold,separator={value_end})"
    listing = f"--format={commit_end}%H%n%s%n{trailers}"
    output = _git(root, ["log", "--reverse", "--topo-order", listing, revisions]).decode("utf-8")
    return tuple(_trailered(commit) for commit in output.split(COMMIT_END)[1:])


def _trailered(listed: str) -> Trailered:
    commit, subject, trailers = [*listed.split("\n", 2), "", ""][:3]
    values = tuple(value.strip() for value in trailers.split(VALUE_END) if value.strip())
    return Trailered(commit, subject, values)


@dataclass(frozen=True)
class OwnCommit:
    """One of a branch's own commits: its hash, its subject line, and the paths it changed."""

    commit: str
    subject: str
    paths: tuple[str, ...]


def own_commits(root: Path, base: str, tip: str) -> tuple[OwnCommit, ...]:
    """Return the branch's own commits from `base` to `tip`, oldest first, paths from `root`.

    Its own commits are those `own_changed_paths` reads: first-parent, no merge.
    """
    listing = f"--format=%x{ord(COMMIT_END):02x}%H%n%s"
    arguments = ["log", "--first-parent", "--no-merges", "--reverse", "--no-renames"]
    output = _git(root, [*arguments, "--relative", "--name-only", listing, f"{base}..{tip}"])
    return tuple(_own(commit) for commit in output.decode("utf-8").split(COMMIT_END)[1:])


def _own(listed: str) -> OwnCommit:
    commit, subject, *names = listed.split("\n")
    return OwnCommit(commit, subject, tuple(sorted(name for name in names if name)))


@dataclass(frozen=True)
class Addition:
    """One commit that adds files: the values of one trailer on it, and the paths it adds."""

    trailers: tuple[str, ...]
    paths: tuple[str, ...]


def additions(root: Path, key: str, pattern: str) -> tuple[Addition, ...]:
    """Return each commit HEAD reaches that adds a path matching the glob `pattern`, oldest first.

    Each carries its `key` trailers' values, as `trailer_values` reads them, and
    the matching paths it adds, relative to the repository's root. A merge adds
    nothing of its own, and a rename is a path added. Parents come before children.
    """
    value_end, commit_end = (f"%x{ord(end):02x}" for end in (VALUE_END, COMMIT_END))
    listing = f"--format={commit_end}%(trailers:key={key},valueonly,unfold,separator={value_end})"
    arguments = ["log", "--reverse", "--topo-order", "--no-renames", "--diff-filter=A"]
    output = _git(root, [*arguments, "--name-only", listing, "--", f":(glob){pattern}"])
    return tuple(_addition(commit) for commit in output.decode("utf-8").split(COMMIT_END)[1:])


def _addition(commit: str) -> Addition:
    trailers, _end, names = commit.partition("\n")
    values = tuple(value.strip() for value in trailers.split(VALUE_END) if value.strip())
    return Addition(values, tuple(sorted(name for name in names.split("\n") if name.strip())))


def changed_lines(root: Path, base: str, tip: str) -> dict[str, tuple[tuple[int, int], ...]]:
    """Return each path `tip` holds with the runs of lines the diff from `base` adds or edits.

    A run is its first and last line, numbered from 1; a line only deleted
    leaves no run, a file added is one run over all its lines, and a file
    deleted or only shortened is left out.
    """
    arguments = ["diff", "--unified=0", "--no-renames", "--no-prefix", "--relative", base, tip]
    diff = _git(root, ["-c", "core.quotePath=false", *arguments])
    return new_side_ranges(diff.decode("utf-8"))


def changed_lines_since(root: Path, base: str) -> dict[str, tuple[tuple[int, int], ...]]:
    """Return each tracked path with the runs of lines the work tree adds or edits since `base`.

    As `changed_lines` reads them; a file git does not track is left out.
    """
    arguments = ["diff", "--unified=0", "--no-renames", "--no-prefix", "--relative", base]
    diff = _git(root, ["-c", "core.quotePath=false", *arguments])
    return new_side_ranges(diff.decode("utf-8"))


def commit_date(root: Path, revision: str) -> str:
    """Return the day `revision` was committed, as `YYYY-MM-DD` in its committer's time zone."""
    return _text(_git(root, ["log", "-1", "--format=%cs", revision])).strip()


def diff_text(root: Path, base: str, tip: str) -> str:
    """Return the diff from `base` to `tip` from `root`, paths without prefixes, as UTF-8 text.

    Each hunk keeps three lines of context, and a renamed file reads as one
    deleted and one added, as `changed_paths` names them.
    """
    arguments = ["diff", "--unified=3", "--no-renames", "--no-prefix", "--relative", base, tip]
    return _git(root, ["-c", "core.quotePath=false", *arguments]).decode("utf-8")


def new_side_ranges(diff: str) -> dict[str, tuple[tuple[int, int], ...]]:
    """Return each file's new-side line runs in a zero-context diff without path prefixes.

    A file's section opens `diff --git` and names its new side `+++ <path>`,
    `+++ /dev/null` for one deleted, before its first hunk, so an added line
    whose text opens `++ ` stays in its hunk; a hunk header reads
    `@@ -<old> +<start>[,<count>] @@`, its count 1 when left out, and a hunk
    whose new side counts 0 lines deletes and holds none.
    """
    ranges: dict[str, list[tuple[int, int]]] = {}
    path: str | None = None
    in_hunks = False
    for line in diff.splitlines():
        if line.startswith(DIFF_GIT):
            path, in_hunks = None, False
        elif line.startswith(NEW_FILE) and not in_hunks:
            # Git ends a path holding a space with a tab, so the line's end stays unambiguous.
            named = line.removeprefix(NEW_FILE).removesuffix("\t")
            path = None if named == DELETED else named
        elif (hunk := HUNK_HEADER.match(line)) is not None:
            in_hunks = True
            start, count = int(hunk["start"]), int(hunk["count"] or "1")
            if count and path is not None:
                ranges.setdefault(path, []).append((start, start + count - 1))
    return {name: tuple(runs) for name, runs in ranges.items()}


def added_paths(root: Path, base: str, tip: str) -> tuple[str, ...]:
    """Return every path added from `base` to `tip`, from `root`; a renamed one's new name too."""
    names = _git(
        root, ["diff", "--name-only", "--no-renames", "--diff-filter=A", "--relative", base, tip]
    )
    return tuple(sorted(names.decode("utf-8").splitlines()))


def deleted_paths(root: Path, base: str, tip: str) -> tuple[str, ...]:
    """Return every path deleted from `base` to `tip`, from `root`; a renamed one is not."""
    names = _git(root, ["diff", "--name-only", "-M", "--diff-filter=D", "--relative", base, tip])
    return tuple(sorted(names.decode("utf-8").splitlines()))


def resolves(root: Path, revision: str) -> bool:
    """Whether `revision` names a commit in the repository at `root`."""
    completed = _run(root, ["rev-parse", "--verify", "--quiet", f"{revision}^{{commit}}"], _Input())
    return completed.returncode == 0


def fetched(root: Path, branch: str) -> str:
    """Return `branch` as the remote `origin` holds it once fetched, else the local branch."""
    remote = f"{REMOTE}{branch}"
    return remote if resolves(root, remote) else branch


def merge_base(root: Path, one: str, other: str) -> str:
    """Return the full SHA of the best common ancestor of two revisions."""
    return _text(_git(root, ["merge-base", one, other]))


def is_ancestor(root: Path, ancestor: str, descendant: str) -> bool:
    """Whether `ancestor` is `descendant` or a commit it descends from."""
    completed = _run(root, ["merge-base", "--is-ancestor", ancestor, descendant], _Input())
    return completed.returncode == 0


def branches(root: Path, prefix: str) -> tuple[str, ...]:
    """Return the short name of every ref under `prefix`, such as `refs/remotes/origin/`, sorted."""
    names = _git(root, ["for-each-ref", "--format=%(refname:short)", prefix])
    return tuple(sorted(names.decode("utf-8").splitlines()))


def first_parent(root: Path, revision: str) -> str:
    """Return the full SHA of the commit's first parent: for a merge, the branch merged into."""
    return _text(_git(root, ["rev-parse", f"{revision}^1"]))


def changed_since(root: Path, base: str, folder: str) -> tuple[str, ...]:
    """Return every path under `folder` the work tree changed from `base`, from `root`.

    A file git does not track yet, and does not ignore, counts as changed.
    """
    names = _git(root, ["diff", "--name-only", "--no-renames", "--relative", base, "--", folder])
    new = _git(root, ["ls-files", "--others", "--exclude-standard", "--", folder])
    return tuple(sorted({*names.decode("utf-8").splitlines(), *new.decode("utf-8").splitlines()}))


def last_commit(root: Path, path: str) -> str | None:
    """Return the full SHA of the last commit that touched `path`, or None when none did."""
    return _text(_git(root, ["log", "-1", "--format=%H", "--", path])) or None


def path_commits(root: Path, path: str) -> tuple[str, ...]:
    """Return each commit on the checked-out branch's own line that changed `path`, oldest first.

    A merge is read against its first parent, so a branch merged in counts at its merge commit.
    """
    arguments = ["log", "--first-parent", "--reverse", "--format=%H", "--", path]
    return tuple(_text(_git(root, arguments)).split())


def last_commit_at(root: Path, revision: str, path: str) -> str | None:
    """Return the last commit up to `revision` that touched `path`, or None when none did."""
    return _text(_git(root, ["log", "-1", "--format=%H", revision, "--", path])) or None


def archive(root: Path, revision: str) -> bytes:
    """Return a tar of the tree `revision` holds under `root`, its paths from `root`."""
    return _git(root, ["archive", "--format=tar", revision])


def show(root: Path, revision: str, path: str) -> bytes:
    """Return the bytes of `path`, relative to `root`, at `revision`."""
    return _git(root, ["show", f"{revision}:./{path}"])


def show_optional(root: Path, revision: str, path: str) -> bytes | None:
    """Return the bytes of `path`, relative to `root`, at `revision`; None when it holds none."""
    if _run(root, ["cat-file", "-e", f"{revision}:./{path}"], _Input()).returncode:
        return None
    return show(root, revision, path)


def branch(root: Path) -> str:
    """Return the name of the branch checked out at `root`, or `HEAD` when none is."""
    return _text(_git(root, ["rev-parse", "--abbrev-ref", "HEAD"]))


def dirty_paths(root: Path) -> tuple[str, ...]:
    """Return every path under `root` the work tree changed from HEAD, or added and not ignored.

    Each is relative to the repository's root; a renamed or copied path is named by
    where it now is.
    """
    status = _git(root, ["status", "--porcelain=v1", "-z", "--untracked-files=all", "--", "."])
    entries = iter(status.decode("utf-8").split("\0"))
    paths = []
    for entry in entries:
        if not entry:
            continue
        state, path = entry[:STATUS_WIDTH], entry[STATUS_WIDTH + 1 :]
        paths.append(path)
        if state[0] in "RC":
            # A rename or copy is followed by the path it came from, which is not dirty.
            next(entries, None)
    return tuple(sorted(paths))


def ignored(root: Path, paths: Sequence[str]) -> tuple[str, ...]:
    """Return, sorted, each of `paths` the ignore rules at `root` match, tracked, absent or not."""
    listed = "".join(f"{path}\0" for path in paths).encode("utf-8")
    arguments = ["check-ignore", "--no-index", "-z", "--stdin"]
    completed = _run(root, arguments, _Input(listed))
    # check-ignore exits 1 when no path is ignored, and above 1 on a failure.
    if completed.returncode > 1:
        msg = f"git check-ignore failed in {root}: {completed.stderr.decode('utf-8', 'replace')}"
        raise GitError(msg)
    return tuple(sorted(name for name in completed.stdout.decode("utf-8").split("\0") if name))


def line_endings(root: Path, paths: list[str]) -> dict[str, LineEndings]:
    """Return the `text` and `eol` attributes git resolves for each path, relative to `root`."""
    output = _git(root, ["check-attr", "-z", "text", "eol", "--", *paths]).decode("utf-8")
    fields = output.split("\0")
    values: dict[str, dict[str, str]] = {}
    for path, attribute, value in zip(fields[0::3], fields[1::3], fields[2::3], strict=False):
        values.setdefault(path, {})[attribute] = value
    return {path: LineEndings(found["text"], found["eol"]) for path, found in values.items()}


def files_on_branch(root: Path, branch: str) -> tuple[str, ...]:
    """Return every file path in the tree of the branch's tip."""
    names = _git(root, ["ls-tree", "-r", "--name-only", f"refs/heads/{branch}"])
    return tuple(names.decode("utf-8").splitlines())


def write_to_branch(root: Path, branch: str, files: Sequence[BranchFile]) -> str:
    """Commit `files` onto `branch` in one commit, creating it as an orphan if absent; return it.

    The branch moves only from the tip it was read at, so a concurrent writer
    makes this fail rather than lose its commit.
    """
    parent = _tip(root, branch)
    with tempfile.TemporaryDirectory() as scratch:
        index = _Input(env={"GIT_INDEX_FILE": str(Path(scratch) / "index")})
        if parent:
            _git(root, ["read-tree", parent], index)
        for file in files:
            blob = _text(_git(root, ["hash-object", "-w", "--stdin"], _Input(file.content)))
            entry = f"100644,{blob},{file.path}"
            _git(root, ["update-index", "--add", "--cacheinfo", entry], index)
        tree = _text(_git(root, ["write-tree"], index))
    parents = ["-p", parent] if parent else []
    message = f"Record {', '.join(file.path for file in files)}"
    commit = _text(_git(root, ["commit-tree", tree, *parents, "-m", message]))
    _git(root, ["update-ref", f"refs/heads/{branch}", commit, parent or ""])
    return commit


def has_origin(root: Path) -> bool:
    """Whether the repository at `root` has the remote `origin`."""
    return "origin" in _text(_git(root, ["remote"])).split()


def hooks_path(root: Path) -> str | None:
    """Return the clone's `core.hooksPath`, as a hook manager such as husky sets it, or None."""
    completed = _run(root, ["config", "--get", "core.hooksPath"], _Input())
    found = _text(completed.stdout) if completed.returncode == 0 else ""
    return found or None


def fetch_branch(root: Path, branch: str) -> None:
    """Set the local `branch` to the remote `origin`'s tip of it; leave it where it is if absent.

    The branch is one no work tree checks out, such as `scoreboard`, so it is
    moved to the remote's tip whatever it held.
    """
    ref = f"refs/heads/{branch}"
    if _text(_git(root, ["ls-remote", "--heads", "origin", ref])):
        _git(root, ["fetch", "--quiet", "origin", f"+{ref}:{ref}"])


def merge(root: Path, branch: str) -> str:
    """Merge `branch` into the checked-out branch with a merge commit; return that commit."""
    _git(root, ["merge", "--quiet", "--no-ff", "--no-edit", branch])
    return head(root)


def fetch(root: Path, branch: str) -> None:
    """Fetch `branch` from the remote `origin`, so `origin/<branch>` names its tip there."""
    _git(root, ["fetch", "--quiet", "origin", branch])


def fetch_ref(root: Path, source: str, refspec: str) -> None:
    """Fetch `refspec`, such as `+refs/heads/main:refs/remotes/x/main`, from `source` to `root`.

    `source` is a repository's URL or path.
    """
    _git(root, ["fetch", "--quiet", source, refspec])


def push(root: Path, branch: str) -> None:
    """Push `branch` to the remote `origin`, setting it as the branch's upstream."""
    _git(root, ["push", "--quiet", "--set-upstream", "origin", branch])


def _tip(root: Path, branch: str) -> str | None:
    completed = _run(root, ["rev-parse", "--verify", "--quiet", f"refs/heads/{branch}"], _Input())
    return _text(completed.stdout) if completed.returncode == 0 else None


def _git(root: Path, arguments: list[str], given: _Input | None = None) -> bytes:
    completed = _run(root, arguments, given or _Input())
    if completed.returncode:
        output = completed.stderr.decode("utf-8", errors="replace")
        msg = f"git {' '.join(arguments)} failed in {root}:\n{output}"
        raise GitError(msg)
    return completed.stdout


def _run(root: Path, arguments: list[str], given: _Input) -> subprocess.CompletedProcess[bytes]:
    git = shutil.which("git")
    if git is None:
        msg = "git is not on PATH"
        raise GitError(msg)
    return subprocess.run(  # noqa: S603 - git, arguments built here
        [git, *SETTINGS, *arguments],
        cwd=root,
        input=given.stdin,
        env=_environment(given.env or {}),
        capture_output=True,
        check=False,
    )


def _environment(extra: Mapping[str, str]) -> dict[str, str]:
    """Return the process's environment without the locators, then `extra` over it."""
    kept = {name: value for name, value in os.environ.items() if name not in LOCATORS}
    return {**kept, **extra}


def _text(output: bytes) -> str:
    return output.decode("utf-8").strip()
