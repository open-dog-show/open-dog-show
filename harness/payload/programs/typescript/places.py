"""Where a source file sits in the canonical layout: its context, its layer, and Main.

The four layer folders are `domain/`, `application/`, `interfaces/` and
`infrastructure/`, wherever they sit: at the top of `src/` in a layer-first
home, one level down in a context-first one (`src/billing/domain/`), and
past the home in another context's home. A file's first path segment that
names a layer is its layer, and the path before it is its context's root,
so two files share a context exactly when they share that root. The
composition root, Main, is `infrastructure/di/`, the one place allowed to
know every layer. A file under no layer folder, an entry point or a
context's index beside its layers, has no place; it belongs to the context
whose root holds it, if any does.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Collection, Mapping

COMPOSITION_ROOT = "di"
INDEX = "index.ts"
PAST_THE_HOME = "../"


class Layer(StrEnum):
    """The four layers, innermost first."""

    DOMAIN = "domain"
    APPLICATION = "application"
    INTERFACES = "interfaces"
    INFRASTRUCTURE = "infrastructure"

    @property
    def rank(self) -> int:
        """Return how far out the layer sits: the domain 0, the two adapter layers 2."""
        return RANKS.get(self, ADAPTER_RANK)

    @property
    def inner(self) -> bool:
        """Whether the layer is one of the two inner ones, which import no outer name."""
        return self.rank < ADAPTER_RANK


ADAPTER_RANK = 2
RANKS: Mapping[Layer, int] = MappingProxyType({Layer.DOMAIN: 0, Layer.APPLICATION: 1})
LAYERS = frozenset(layer.value for layer in Layer)


@dataclass(frozen=True)
class Place:
    """A file's context root, its layer, and whether it is in the composition root."""

    context: str
    layer: Layer
    main: bool = False


def place_of(path: str) -> Place | None:
    """Return where a file sits, from its path; None for a file under no layer folder."""
    segments = path.split("/")
    for index, segment in enumerate(segments[:-1]):
        if segment in LAYERS:
            layer = Layer(segment)
            main = layer is Layer.INFRASTRUCTURE and segments[index + 1] == COMPOSITION_ROOT
            return Place("/".join(segments[:index]), layer, main=main)
    return None


def in_application(path: str) -> bool:
    """Whether a source file sits in an `application/` layer folder."""
    place = place_of(path)
    return place is not None and place.layer is Layer.APPLICATION


def context_of(path: str, roots: Collection[str]) -> str | None:
    """Return the context a file belongs to: its place's, or else the deepest of `roots` holding it.

    Past the home no root is known, so an `index.ts` there is taken as the
    index of a context rooted at its folder. None for any other file under no
    layer folder that no root holds, an entry point beside the contexts.
    """
    place = place_of(path)
    if place is not None:
        return place.context
    holding = [root for root in roots if path.startswith(f"{root}/")]
    folder, _, name = path.rpartition("/")
    if not holding and path.startswith(PAST_THE_HOME) and name == INDEX:
        return folder
    return max(holding, key=len, default=None)


def index_of(context: str) -> str:
    """Return the path of a context's index: the `index.ts` beside its layer folders."""
    return f"{context}/{INDEX}"
