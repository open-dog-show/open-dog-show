"""The Diff a Ticket review judges (ADR-0030): its files and their hunks, read from git's text.

A reviewer sees the whole Diff; a Verifier sees only the hunks a Finding
cites, so the Diff is held as hunks, each with its new-side lines. A line a
Finding names is one of a hunk's new-side lines, context or added; a deleted
line has no new-side number and is cited by the hunk's line after it. A
binary file, or a file whose mode alone changed, has no hunk and is still a
touched path, so a rule file scoped to it still matches.
"""

import re
from dataclasses import dataclass, field

DIFF_GIT = "diff --git "
OLD_FILE, NEW_FILE, NO_FILE = "--- ", "+++ ", "/dev/null"
HUNK_HEADER = re.compile(r"@@ -\d+(?:,\d+)? \+(?P<start>\d+)(?:,(?P<count>\d+))? @@")
ADDED, REMOVED, CONTEXT = "+", "-", " "
# The column a numbered hunk line gives its number.
WIDTH = 5


@dataclass(frozen=True)
class Hunk:
    """One hunk of a file's diff: its header, and each line with its mark, ` `, `+` or `-`.

    `start` is the new side's first line, numbered from 1.
    """

    header: str
    start: int
    lines: tuple[str, ...]

    @property
    def text(self) -> str:
        """Return the hunk as the diff reads it: its header, then its lines."""
        return "\n".join((self.header, *self.lines))

    @property
    def new_side(self) -> tuple[str, ...]:
        """Return the hunk's lines as the tip holds them, context and added, unmarked."""
        return tuple(line[1:] for line in self.lines if line[:1] in {ADDED, CONTEXT})

    @property
    def added(self) -> tuple[str, ...]:
        """Return the lines the hunk adds, unmarked."""
        return tuple(line[1:] for line in self.lines if line.startswith(ADDED))

    def holds(self, line: int) -> bool:
        """Whether `line` of the tip's file is one of the hunk's new-side lines."""
        return self.start <= line < self.start + len(self.new_side)

    def numbered(self) -> tuple[str, ...]:
        """Return the hunk's lines as a prompt shows them, each new-side line with its number.

        A deleted line has no number in the tip's file, so its column is blank.
        """
        shown: list[str] = []
        number = self.start
        for line in self.lines:
            if line.startswith(REMOVED):
                shown.append(f"{'':>{WIDTH}} {line}")
            else:
                shown.append(f"{number:>{WIDTH}} {line}")
                number += 1
        return tuple(shown)


@dataclass(frozen=True)
class FileDiff:
    """One file's part of the Diff: its path from the home, and its hunks in order."""

    path: str
    hunks: tuple[Hunk, ...]

    @property
    def text(self) -> str:
        """Return the file's part as a reviewer reads it: its path, then each hunk."""
        return "\n".join((f"{NEW_FILE}{self.path}", *(hunk.text for hunk in self.hunks)))


@dataclass(frozen=True)
class ReviewDiff:
    """The Diff from the base to the tip, file by file in path order."""

    files: tuple[FileDiff, ...]

    @property
    def paths(self) -> tuple[str, ...]:
        """Return every path the Diff touches, added, edited or deleted."""
        return tuple(file.path for file in self.files)

    @property
    def added(self) -> str:
        """Return every line the Diff adds, one per line, in file order."""
        return "\n".join(line for file in self.files for h in file.hunks for line in h.added)

    def file(self, path: str) -> FileDiff | None:
        """Return the part of the Diff on `path`, None when the Diff does not touch it."""
        return next((file for file in self.files if file.path == path), None)

    def citing(self, path: str, line: int) -> Hunk | None:
        """Return the hunk of `path` that holds `line` of the tip's file, None when none does."""
        file = self.file(path)
        if file is None:
            return None
        return next((hunk for hunk in file.hunks if hunk.holds(line)), None)


@dataclass
class _File:
    """One file's part being read: the paths its headers name, and its hunks so far."""

    named: str
    old: str | None = None
    new: str | None = None
    hunks: list[Hunk] = field(default_factory=list)

    def name(self, line: str) -> None:
        """Record the path a `---` or `+++` header names, none for `/dev/null`."""
        named = line[len(OLD_FILE) :].removesuffix("\t")
        path = None if named == NO_FILE else named
        if line.startswith(OLD_FILE):
            self.old = path
        else:
            self.new = path

    def done(self) -> FileDiff:
        """Return the file's part, named by its new side, else its old side, else its header."""
        return FileDiff(self.new or self.old or self.named, tuple(self.hunks))


@dataclass
class _Reader:
    """The Diff being read line by line: its files so far, and the hunk under way, if any."""

    files: list[_File] = field(default_factory=list)
    header: str = ""
    start: int = 0
    lines: list[str] | None = None

    def read(self, line: str) -> None:
        """Take one line of the diff's text."""
        if line.startswith(DIFF_GIT):
            self.close()
            self.files.append(_File(line.removeprefix(DIFF_GIT).split(" ", 1)[0]))
        elif not self.files:
            return
        elif self.lines is None and line.startswith((OLD_FILE, NEW_FILE)):
            self.files[-1].name(line)
        elif (hunk := HUNK_HEADER.match(line)) is not None:
            self.close()
            self.header, self.start, self.lines = line, int(hunk["start"]), []
        elif self.lines is not None and line[:1] in {ADDED, REMOVED, CONTEXT}:
            self.lines.append(line)

    def close(self) -> None:
        """Add the hunk under way, if any, to the last file."""
        if self.lines is not None:
            self.files[-1].hunks.append(Hunk(self.header, self.start, tuple(self.lines)))
        self.lines = None


def parse_diff(text: str) -> ReviewDiff:
    """Return the Diff `git diff --no-prefix` wrote as `text`, its files sorted by path.

    Git's no-newline-at-end-of-file marker is no line of the hunk.
    """
    reader = _Reader()
    for line in text.replace("\r\n", "\n").split("\n"):
        reader.read(line)
    reader.close()
    return ReviewDiff(tuple(sorted((f.done() for f in reader.files), key=lambda f: f.path)))
