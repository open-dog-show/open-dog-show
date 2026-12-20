"""What a constraint check reads: one context's two models and its Wire mapping."""

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from payload.programs.wire_mapping import WireMapping

if TYPE_CHECKING:
    from payload.programs.code_model import CodeModel
    from payload.programs.context_model import ContextModel


@dataclass(frozen=True)
class Models:
    """One context's Code model, the Context model its Slices and Rules are named in, its mapping.

    The Wire mapping is the empty one where a check reads none.
    """

    code: CodeModel
    context: ContextModel
    wire: WireMapping = field(default_factory=WireMapping)
