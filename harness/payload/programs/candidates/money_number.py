"""Missing Value Object's residual (ADR-0030, ADR-0046, EAA-MNY-01): money held in a float.

Which primitive stands for a domain concept is decided in the Translation in
a stormed context (H01) and left to taste in a Legacy one, except money,
whose float gives wrong results. TypeScript's `number` is a float, so the
candidate is each field, property, parameter or variable the change writes
whose name is money's, a word of `MONEY` in it, typed `number`; the
definite-defect reviewer judges whether it holds money.
"""

from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.candidates.changed import shape_hits
from payload.programs.gates.hit import Rule
from payload.programs.review.glossary import words
from payload.programs.typescript.syntax import text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.candidates.changed import Changes
    from payload.programs.gates.hit import Hit

ROW = "EAA-MNY-01"
MONEY_FLOAT = Rule(ROW, "money-as-number", ROW)
MONEY = frozenset(
    {
        "price",
        "amount",
        "cost",
        "total",
        "fee",
        "money",
        "balance",
        "salary",
        "payment",
        "charge",
        "tax",
        "discount",
        "wage",
        "refund",
    }
)
# Each node that names a value and types it, and the field that names it.
TYPED = MappingProxyType(
    {
        "required_parameter": "pattern",
        "optional_parameter": "pattern",
        "public_field_definition": "name",
        "property_signature": "name",
        "variable_declarator": "name",
    }
)


def judge(changes: Changes) -> list[Hit]:
    """Return a candidate per money-named value the change types as `number`."""
    return shape_hits(changes, MONEY_FLOAT, _money_numbers)


def _money_numbers(_path: str, root: Node) -> Iterator[tuple[Node, str]]:
    for node in walk(root):
        named = TYPED.get(node.type)
        if named is None:
            continue
        name = text(node.child_by_field_name(named))
        typed = text(node.child_by_field_name("type")).removeprefix(":").strip()
        if typed == "number" and MONEY & set(words(name).split(" ")):
            yield node, f"`{name}` is money, typed `number`, a float"
