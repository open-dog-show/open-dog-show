"""The tree a revision holds at a context's home, written to a scratch folder for a program to read.

A program that judges or compares a past state, the Translation branch's tip a
re-fill is judged against or the models on main a Translation is compared with,
reads that revision's files through the same loaders it reads the work tree
with: git writes the revision's tree under the home into a scratch folder,
which is removed when the program is done with it.
"""

import tarfile
import tempfile
from contextlib import contextmanager
from io import BytesIO
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs import git

if TYPE_CHECKING:
    from collections.abc import Iterator


@contextmanager
def tree_at(home: Path, revision: str) -> Iterator[Path]:
    """Yield a scratch folder holding the tree `revision` holds at `home`."""
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        with tarfile.open(fileobj=BytesIO(git.archive(home, revision)), mode="r:") as archive:
            archive.extractall(root, filter="data")
        yield root
