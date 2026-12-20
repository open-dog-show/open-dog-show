"""What crosses a context's index (CA-BND-01): the names an importer takes, each plain or not.

Read from the syntax tree alone, so a Legacy context, which has no Code model,
is judged from its files. An importer's named imports from one module are
the names that module exports, aliases read back to them; a default or a
namespace import names none. A module's declarations are its top-level
type aliases, interfaces, classes, enums, functions and constants, exported
or not; its re-exports are each `export { name } from` and `export * from`.

A type is plain when it resolves to primitives and records of them: a
predefined type such as `string` or `boolean`, a literal or a template of
literals, an object type or an interface whose every member is a property
or an index signature of a plain type, an array, a tuple, a union or an
intersection of plain types, `ReadonlyArray`, `Array`, `Readonly` or
`Record` of plain types, an enum, or a type alias or an interface the same
file declares that is plain. A class carries behaviour and identity, a
method or a function type is no data, and a name the file does not declare
cannot be judged from it, so each is not plain: the check fails closed.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.typescript.imports import resolve
from payload.programs.typescript.syntax import parse, string_value, text, walk

if TYPE_CHECKING:
    from collections.abc import Iterator

    from tree_sitter import Node

TYPE_DECLARATIONS = frozenset({"type_alias_declaration", "interface_declaration"})
CLASSES = frozenset({"class_declaration", "abstract_class_declaration"})
DECLARATIONS = frozenset({*TYPE_DECLARATIONS, *CLASSES, "enum_declaration", "function_declaration"})
PLAIN_LEAVES = frozenset({"predefined_type", "literal_type", "template_literal_type"})
PLAIN_PREDEFINED = frozenset(
    {"string", "number", "boolean", "bigint", "null", "undefined", "never"}
)
PLAIN_WRAPPERS = frozenset({"Array", "ReadonlyArray", "Readonly", "Record"})
COMPOSITES = frozenset(
    {
        "union_type",
        "intersection_type",
        "parenthesized_type",
        "array_type",
        "readonly_type",
        "tuple_type",
        "optional_type",
        "type_arguments",
    }
)
MEMBERS = frozenset({"property_signature", "index_signature"})
STRUCTURE = frozenset({"object_type", "interface_body"})
NOT_A_TYPE = "value"
# How many re-exports a name is followed through before it is taken as unresolved.
REEXPORT_DEPTH = 8


@dataclass(frozen=True)
class Module:
    """One module's top-level declarations by name, and its re-exports.

    `named` maps a re-exported name to the module it comes from and its name
    there; `starred` lists each module an `export *` re-exports whole.
    """

    declared: Mapping[str, Node]
    named: Mapping[str, tuple[str, str]]
    starred: tuple[str, ...]


def imported_names(source: bytes, specifier: str) -> tuple[str, ...]:
    """Return each name an importer's named imports take from the module `specifier` names.

    An alias is read back to the name the module exports; a default or namespace import names none.
    """
    names: list[str] = []
    for node in walk(parse(source)):
        if node.type == "import_statement" and _from(node) == specifier:
            names += [text(spec.child_by_field_name("name")) for spec in _specifiers(node)]
    return tuple(names)


def read_module(source: bytes) -> Module:
    """Return a module's top-level declarations and its re-exports."""
    declared: dict[str, Node] = {}
    named: dict[str, tuple[str, str]] = {}
    starred: list[str] = []
    for node in parse(source).named_children:
        inner = node.child_by_field_name("declaration") if node.type == "export_statement" else node
        declared.update(_declared(inner))
        origin = _from(node) if node.type == "export_statement" else None
        if origin is None:
            continue
        clause = [child for child in node.named_children if child.type == "export_clause"]
        if not clause:
            starred.append(origin)
        for spec in (c for c in clause for c in c.named_children if c.type == "export_specifier"):
            exported = spec.child_by_field_name("alias") or spec.child_by_field_name("name")
            named[text(exported)] = (origin, text(spec.child_by_field_name("name")))
    return Module(declared, named, tuple(starred))


def kind_of(declaration: Node) -> str:
    """Return what a declaration declares: its node type, or `value` for a function or constant."""
    if declaration.type in {*TYPE_DECLARATIONS, *CLASSES, "enum_declaration"}:
        return declaration.type
    return NOT_A_TYPE


def is_plain(declaration: Node, module: Module) -> bool:
    """Whether a type declaration of `module` resolves to primitives and records of them."""
    return _plain_declaration(declaration, module, frozenset())


@dataclass(frozen=True)
class Resolver:
    """The home's source texts, by path, which a name an index offers is resolved in."""

    texts: Mapping[str, str]

    def not_plain(self, name: str, index: str) -> str | None:
        """Return why a name the index at `index` offers is no plain type; None when it is.

        A function or a constant is no type, and passes.
        """
        found = self.declaration(name, index, REEXPORT_DEPTH)
        if found is None:
            return "resolves to no declaration the index's context holds; it cannot be judged"
        declaration, module = found
        if kind_of(declaration) == NOT_A_TYPE or is_plain(declaration, module):
            return None
        return "is not plain data: cross the boundary with records of primitives"

    def declaration(self, name: str, path: str, depth: int) -> tuple[Node, Module] | None:
        """Return the declaration `name` resolves to from the module at `path`, and its module.

        Followed through named and starred re-exports, at most `depth` deep.
        """
        if depth == 0 or path not in self.texts:
            return None
        module = read_module(self.texts[path].encode("utf-8"))
        if name in module.declared:
            return module.declared[name], module
        sources = frozenset(self.texts)
        if name in module.named:
            specifier, original = module.named[name]
            onward = [(original, resolve(path, specifier, sources))]
        else:
            onward = [(name, resolve(path, specifier, sources)) for specifier in module.starred]
        found = (self.declaration(each, there, depth - 1) for each, there in onward)
        return next((declared for declared in found if declared is not None), None)


def _plain_declaration(declaration: Node, module: Module, seen: frozenset[str]) -> bool:
    if declaration.type == "enum_declaration":
        return True
    if declaration.type not in TYPE_DECLARATIONS:
        return False
    name = text(declaration.child_by_field_name("name"))
    if name in seen:
        return True
    body = declaration.child_by_field_name(
        "value" if declaration.type == "type_alias_declaration" else "body"
    )
    return body is not None and _plain(body, module, seen | {name})


def _plain(node: Node, module: Module, seen: frozenset[str]) -> bool:
    judged = JUDGES.get(node.type)
    return judged is not None and judged(node, module, seen)


def _leaf(node: Node, _module: Module, _seen: frozenset[str]) -> bool:
    return node.type != "predefined_type" or text(node) in PLAIN_PREDEFINED


def _structure(node: Node, module: Module, seen: frozenset[str]) -> bool:
    return all(_plain_member(member, module, seen) for member in node.named_children)


def _composite(node: Node, module: Module, seen: frozenset[str]) -> bool:
    return all(_plain(child, module, seen) for child in _types(node))


def _generic(node: Node, module: Module, seen: frozenset[str]) -> bool:
    arguments = node.child_by_field_name("type_arguments")
    plain_arguments = arguments is None or _plain(arguments, module, seen)
    return text(node.child_by_field_name("name")) in PLAIN_WRAPPERS and plain_arguments


def _named(node: Node, module: Module, seen: frozenset[str]) -> bool:
    if text(node) in PLAIN_PREDEFINED:
        return True  # the grammar reads some, `bigint` among them, as a name
    declared = module.declared.get(text(node))
    return declared is not None and _plain_declaration(declared, module, seen)


type Judge = Callable[[Node, Module, frozenset[str]], bool]
JUDGES: Mapping[str, Judge] = MappingProxyType(
    {
        **dict.fromkeys(PLAIN_LEAVES, _leaf),
        **dict.fromkeys(STRUCTURE, _structure),
        **dict.fromkeys(COMPOSITES, _composite),
        "generic_type": _generic,
        "type_identifier": _named,
    }
)


def _plain_member(member: Node, module: Module, seen: frozenset[str]) -> bool:
    if member.type not in MEMBERS:
        return member.type == "comment"
    annotation = [child for child in member.named_children if child.type == "type_annotation"]
    return all(_plain(child, module, seen) for a in annotation for child in a.named_children)


def _types(node: Node) -> Iterator[Node]:
    """Yield the type nodes a composite holds, the literal keywords around them left out."""
    yield from (child for child in node.named_children if child.type != "readonly")


def _declared(node: Node | None) -> Iterator[tuple[str, Node]]:
    if node is None:
        return
    if node.type in DECLARATIONS:
        name = node.child_by_field_name("name")
        if name is not None:
            yield text(name), node
    elif node.type == "lexical_declaration":
        for declarator in node.named_children:
            name = declarator.child_by_field_name("name")
            if declarator.type == "variable_declarator" and name is not None:
                yield text(name), node


def _from(statement: Node) -> str | None:
    return string_value(statement.child_by_field_name("source"))


def _specifiers(statement: Node) -> Iterator[Node]:
    for clause in (c for c in statement.named_children if c.type == "import_clause"):
        for named in (c for c in clause.named_children if c.type == "named_imports"):
            yield from (c for c in named.named_children if c.type == "import_specifier")
