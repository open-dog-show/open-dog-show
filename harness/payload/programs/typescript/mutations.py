"""Every write a TypeScript file makes to what it did not create, found in its syntax tree.

HAR-GATE-FILLMUT: a Fill receives deep-readonly state and inputs, but the
compiler lets a readonly value reach a mutable parameter or a mutable alias,
and a `-readonly` mapped type strips the modifier. So in a Fill file every
assignment, `++`, `--` and `delete`, every reference to a mutating method,
and the first argument of every call to a function that changes it, such as
`Object.assign` or `Reflect.set`, must fall on a value the Fill created; and
no mapped type may strip readonly.

What the Fill created is decided from the syntax alone, and fails closed:
- a literal, a `new` expression, or a call that returns a new value (`slice`,
  `map`, `toSorted`, `Array`, `Array.from`, `structuredClone` and the like) is
  created;
- a name is created when every declaration and plain assignment of it in the
  file gives it such a value, and nothing binds it as a parameter, a loop
  variable, a catch parameter or a destructured name;
- a `reduce` or `reduceRight` callback's accumulator is created when the
  call starts it on a fresh value and every return of the callback hands back
  the accumulator itself or a fresh value, so no step can hold a given one;
- a member of a created value is not created: it may hold a given value.
A local the Fill declared with `let` or `var` may be rebound; a parameter or
a name the file never declares may not. A member read through a computed key
that is not a string literal is not judged. Failing closed, a Fill that
mutates what it built but handed on, through a helper's parameter, is a hit,
as is a method sharing a mutator's name, such as a Temporal value's `add`;
the human suppresses such a hit.
"""

import itertools
from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import brief, finding, parse, text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding


class Mutation(StrEnum):
    """The kinds of write a Fill file can make to what it did not create."""

    ASSIGNMENT = "assignment"
    MUTATING_CALL = "mutating call"
    READONLY_STRIPPED = "-readonly mapped type"


# The methods that change their receiver: an array's, a Map's or Set's, and a Date's setters.
MUTATORS = frozenset(
    {
        *("copyWithin", "fill", "pop", "push", "reverse", "shift", "sort", "splice", "unshift"),
        *("add", "clear", "delete", "set"),
        *("setDate", "setFullYear", "setHours", "setMilliseconds", "setMinutes", "setMonth"),
        *("setSeconds", "setTime", "setUTCDate", "setUTCFullYear", "setUTCHours"),
        *("setUTCMilliseconds", "setUTCMinutes", "setUTCMonth", "setUTCSeconds", "setYear"),
    }
)
# The functions that change their first argument.
TARGET_MUTATORS = frozenset(
    {
        *("Object.assign", "Object.defineProperty", "Object.defineProperties"),
        *("Object.freeze", "Object.preventExtensions", "Object.seal", "Object.setPrototypeOf"),
        *("Reflect.defineProperty", "Reflect.deleteProperty", "Reflect.preventExtensions"),
        *("Reflect.set", "Reflect.setPrototypeOf"),
    }
)
# The methods and functions that return a new array or object rather than their receiver.
COPIES = frozenset(
    {"concat", "filter", "flat", "flatMap", "map", "slice", "toReversed", "toSorted", "toSpliced"}
    | {"with"}
)
COPY_FUNCTIONS = frozenset(
    {
        *("Array.from", "Array.of", "Object.entries", "Object.fromEntries", "Object.keys"),
        *("Array", "Object.values", "structuredClone"),
    }
)
LITERALS = frozenset(
    {"array", "new_expression", "number", "object", "regex", "string", "template_string"}
)
WRITES = frozenset({"assignment_expression", "augmented_assignment_expression"})
MEMBERS = frozenset({"member_expression", "subscript_expression"})
NAMES = frozenset({"identifier", "shorthand_property_identifier_pattern"})
REBINDING = frozenset({"let", "var"})
REDUCERS = frozenset({"reduce", "reduceRight"})
CALLBACKS = frozenset({"arrow_function", "function_expression"})
# A `reduce` call that starts its accumulator passes the callback and the start.
STARTED = 2


@dataclass(frozen=True)
class _Bindings:
    """The file's names: those holding only values the Fill created, and those it may rebind."""

    created: frozenset[str]
    rebindable: frozenset[str]


def find_mutations(source: bytes) -> list[Finding[Mutation]]:
    """Return every write in `source` to what the file did not create, in source order."""
    root = parse(source)
    bindings = _scan(root)
    return [found for node in walk(root) for found in _found(node, bindings)]


def _found(node: Node, bindings: _Bindings) -> list[Finding[Mutation]]:
    target = _write_target(node)
    if target is not None:
        return _writes(target, node, bindings)
    if node.type in MEMBERS:
        return _mutator_reference(node, bindings.created)
    if node.type == "call_expression":
        return _target_mutator(node, bindings.created)
    return (
        [finding(Mutation.READONLY_STRIPPED, node, brief(node))] if _strips_readonly(node) else []
    )


def _write_target(node: Node) -> Node | None:
    """Return what an assignment, `++`, `--` or `delete` writes; None for any other node."""
    if node.type in WRITES:
        return _field(node, "left")
    if node.type == "update_expression" or _deletes(node):
        return _field(node, "argument")
    return None


def _writes(target: Node, at: Node, bindings: _Bindings) -> list[Finding[Mutation]]:
    """Return an assignment finding on `at` for each part of `target` the Fill did not create."""
    found = []
    for leaf in _leaves(target):
        if leaf.type in NAMES:
            allowed = text(leaf) in bindings.rebindable
        elif leaf.type in MEMBERS:
            allowed = _created(_field(leaf, "object"), bindings.created)
        else:
            allowed = False
        if not allowed:
            found.append(finding(Mutation.ASSIGNMENT, at, brief(leaf)))
    return found


def _mutator_reference(member: Node, created: frozenset[str]) -> list[Finding[Mutation]]:
    """Return a finding when `member` names a mutating method of a value the Fill did not create."""
    if _member_name(member) not in MUTATORS or _created(_field(member, "object"), created):
        return []
    if text(member) in TARGET_MUTATORS and _called(member):
        return []  # a call to `Reflect.set` is judged by its first argument instead
    return [finding(Mutation.MUTATING_CALL, member, brief(member))]


def _called(function: Node) -> bool:
    """Whether `function` is what a call calls, not a reference to it passed on."""
    call = function.parent
    if call is None or call.type != "call_expression":
        return False
    return call.child_by_field_name("function") == function


def _target_mutator(call: Node, created: frozenset[str]) -> list[Finding[Mutation]]:
    """Return a finding when `call` changes its first argument and the Fill did not create it."""
    function = text(call.child_by_field_name("function"))
    if function not in TARGET_MUTATORS:
        return []
    arguments = _field(call, "arguments").named_children
    if arguments and _created(arguments[0], created):
        return []
    return [finding(Mutation.MUTATING_CALL, call, function)]


def _strips_readonly(node: Node) -> bool:
    """Whether a mapped type strips readonly: a `-` token right before `readonly`."""
    kinds = (child.type for child in node.children)
    return any(pair == ("-", "readonly") for pair in itertools.pairwise(kinds))


def _deletes(node: Node) -> bool:
    return (
        node.type == "unary_expression" and text(node.child_by_field_name("operator")) == "delete"
    )


def _member_name(member: Node) -> str | None:
    """Return the name a member reads: its property, or a string-literal key; None otherwise."""
    if member.type == "member_expression":
        return text(member.child_by_field_name("property"))
    index = member.child_by_field_name("index")
    if index is None or index.type != "string":
        return None
    return text(index)[1:-1]


def _created(node: Node, created: frozenset[str]) -> bool:
    """Whether `node` is a value the Fill created: a fresh value, or a name holding only those."""
    node = _unwrapped(node)
    if node.type == "identifier":
        return text(node) in created
    return _fresh(node)


def _fresh(node: Node) -> bool:
    """Whether `node` builds a new value: a literal, a `new`, or a call returning a copy."""
    node = _unwrapped(node)
    if node.type in LITERALS:
        return True
    if node.type != "call_expression":
        return False
    function = _field(node, "function")
    if text(function) in COPY_FUNCTIONS:
        return True
    return function.type == "member_expression" and _member_name(function) in COPIES


def _unwrapped(node: Node) -> Node:
    while node.type == "parenthesized_expression":
        node = node.named_children[0]
    return node


def _accumulator(function: Node) -> str | None:
    """Return the name of a `reduce` callback's accumulator the Fill created; None otherwise.

    The call passes the callback and a fresh starting value, and every value
    the callback returns is the accumulator or a fresh value.
    """
    arguments = function.parent
    call = arguments.parent if arguments is not None else None
    if arguments is None or call is None or call.type != "call_expression":
        return None
    callee = _field(call, "function")
    passed = arguments.named_children
    reduces = callee.type == "member_expression" and _member_name(callee) in REDUCERS
    if not reduces or len(passed) != STARTED or passed[0] != function or not _fresh(passed[1]):
        return None
    name = _first_parameter(function)
    if name is None or not all(_hands_back(value, name) for value in _returned(function)):
        return None
    return name


def _first_parameter(function: Node) -> str | None:
    """Return a function's first parameter's name, when it is a plain name."""
    single = function.child_by_field_name("parameter")
    if single is not None:
        return text(single)
    parameters = _field(function, "parameters").named_children
    first = parameters[0].child_by_field_name("pattern") if parameters else None
    return text(first) if first is not None and first.type == "identifier" else None


def _returned(function: Node) -> Iterator[Node]:
    """Yield each value the function returns: an arrow's expression body, or each `return`'s."""
    body = _field(function, "body")
    if body.type != "statement_block":
        yield body
        return
    yield from (
        statement.named_children[0]
        for statement in _own_nodes(body)
        if statement.type == "return_statement" and statement.named_children
    )


def _own_nodes(node: Node) -> Iterator[Node]:
    """Yield `node`'s named nodes, not descending into a nested function."""
    for child in node.named_children:
        yield child
        if child.type not in CALLBACKS:
            yield from _own_nodes(child)


def _hands_back(value: Node, accumulator: str) -> bool:
    """Whether a returned value is the accumulator itself or a fresh value, on every branch."""
    value = _unwrapped(value)
    match value.type:
        case "sequence_expression":
            return _hands_back(value.named_children[-1], accumulator)
        case "ternary_expression":
            branches = (_field(value, "consequence"), _field(value, "alternative"))
            return all(_hands_back(branch, accumulator) for branch in branches)
        case "identifier":
            return text(value) == accumulator
    return _fresh(value)


def _leaves(target: Node) -> Iterator[Node]:
    """Yield what a write target writes: itself, or each name or member a pattern destructures."""
    match target.type:
        case "array_pattern" | "object_pattern" | "rest_pattern":
            parts = target.named_children
        case "pair_pattern":
            parts = [_field(target, "value")]
        case "assignment_pattern" | "object_assignment_pattern":
            parts = [_field(target, "left")]
        case "parenthesized_expression":
            parts = target.named_children[:1]
        case _:
            yield target
            return
    for part in parts:
        yield from _leaves(part)


def _field(node: Node, name: str) -> Node:
    child = node.child_by_field_name(name)
    if child is None:
        msg = f"a {node.type} at line {node.start_point.row + 1} has no {name}"
        raise ValueError(msg)
    return child


@dataclass
class _Scan:
    """The names the walk has seen: whether each holds only created values, and how bound."""

    fresh: dict[str, bool] = field(default_factory=dict)
    rebindable: set[str] = field(default_factory=set)
    bound: set[str] = field(default_factory=set)

    def note(self, name: str, *, fresh: bool) -> None:
        """Record a value given to `name`; it stays created only while every value is fresh."""
        self.fresh[name] = self.fresh.get(name, True) and fresh

    def declarator(self, declarator: Node) -> None:
        """Record a declaration: a name and its value, or the names a pattern binds."""
        name = _field(declarator, "name")
        if name.type != "identifier":
            self.bound.update(_names(name))
            return
        value = declarator.child_by_field_name("value")
        self.note(text(name), fresh=value is None or _fresh(value))
        if declarator.parent is not None and _kind(declarator.parent) in REBINDING:
            self.rebindable.add(text(name))

    def assignment(self, assignment: Node) -> None:
        """Record a plain assignment's value, given to its name or to each name it destructures."""
        left = _field(assignment, "left")
        if left.type == "identifier":
            self.note(text(left), fresh=_fresh(_field(assignment, "right")))
            return
        for name in _names(left):
            self.note(name, fresh=False)

    def binder(self, node: Node) -> None:
        """Record the names a parameter list, a loop or a catch clause binds."""
        match node.type:
            case "formal_parameters":
                names = {text(n) for n in walk(node) if n.type in NAMES}
                self.bound.update(names - self.accumulator(node.parent))
            case "arrow_function" | "catch_clause" | "for_in_statement":
                field_name = {"arrow_function": "parameter", "catch_clause": "parameter"}
                bound = node.child_by_field_name(field_name.get(node.type, "left"))
                names = set(_names(bound)) if bound is not None else set()
                self.bound.update(names - self.accumulator(node))

    def accumulator(self, function: Node | None) -> set[str]:
        """Record and return a `reduce` callback's created accumulator; none for another node."""
        if function is None or function.type not in CALLBACKS:
            return set()
        name = _accumulator(function)
        if name is None:
            return set()
        self.note(name, fresh=True)
        return {name}

    def bindings(self) -> _Bindings:
        """Return the created and rebindable names, less every name bound otherwise."""
        created = frozenset(name for name, fresh in self.fresh.items() if fresh)
        return _Bindings(created - self.bound, frozenset(self.rebindable - self.bound))


def _scan(root: Node) -> _Bindings:
    scan = _Scan()
    for node in walk(root):
        if node.type == "variable_declarator":
            scan.declarator(node)
        elif node.type == "assignment_expression":
            scan.assignment(node)
        else:
            scan.binder(node)
    return scan.bindings()


def _names(target: Node) -> list[str]:
    """Return the names a binding or write target binds, leaving members aside."""
    return [text(leaf) for leaf in _leaves(target) if leaf.type in NAMES]


def _kind(declaration: Node) -> str:
    """Return a declaration's keyword: `const`, `let` or `var`."""
    if declaration.type == "variable_declaration":
        return "var"
    return text(declaration.child_by_field_name("kind"))
