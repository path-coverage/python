"""Which code a cover glob's ::qualname keeps: that of the def or class
it names, and of every scope its code makes, so a run can report one
function or class alone. Each code object is keyed as Python names it,
by (co_name, co_firstlineno). Example: cover "src/orders.py::Order.ship"."""

import ast

# Between a cover glob and the qualname it narrows to.
SEPARATOR = "::"

# The nodes a qualname's names name.
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)

# The nodes Python compiles to a code object of their own, its frame not
# that of the code around it.
SCOPES = (*DEFS, ast.Lambda, ast.GeneratorExp)

# The scopes whose code has a flow of its own: a def's. Every other
# scope's code runs in the flow of the code around it.
FLOWS = (ast.FunctionDef, ast.AsyncFunctionDef)

# The name Python gives the code object of a scope with no name of its own,
# and of a module.
SCOPE_NAMES = {ast.Lambda: "<lambda>", ast.GeneratorExp: "<genexpr>"}
MODULE_NAME = "<module>"


def parse(cover):
    """(glob, kept) of a cover entry: its file glob, and kept(source,
    path), the keys of the code measured in the file at path, of source.
    For a cover with no :: they are all of them, as whole gives them. For
    one with, they are those named gives for its qualname; ValueError
    naming cover, path and the first name missing for a file holding none.
    A qualname that is not names joined by dots is refused, naming it.
    Example: "src/orders.py::Order.ship" gives "src/orders.py" and the keys
    of ship's code."""
    glob, separator, qualname = cover.partition(SEPARATOR)
    if not separator:
        return glob, lambda source, path: whole(source)
    if not _is_qualname(qualname):
        raise ValueError(f"cover {cover!r}: {qualname!r} is not a qualname")
    return glob, lambda source, path: _named(cover, qualname, source, path)


def glob(cover):
    """The file glob of a cover entry, without any ::qualname. Example:
    "src/orders.py::Order.ship" gives "src/orders.py"."""
    return cover.partition(SEPARATOR)[0]


def _is_qualname(text):
    """True when text is names joined by dots, each a Python identifier,
    eg Order.ship; False for '', 'Order.', 'Order::ship' or ' Order'."""
    for part in text.split("."):
        if not part.isidentifier():
            return False
    return True


def _named(cover, qualname, source, path):
    """The keys of the code that qualname keeps in source, the file at
    path, as named gives them; ValueError naming cover, path and the first
    name missing, for a file holding none of it."""
    kept = named(source, qualname)
    if not kept:
        raise ValueError(f"cover {cover!r}: {lacking(source, qualname, path)}")
    return kept


def whole(source):
    """The keys, as code_key gives them, of all of source's code: its
    module's and each of its scopes'. A file covered whole keeps these."""
    tree = ast.parse(source)
    return _made_by(tree, {tree})


def named(source, qualname):
    """The keys, as code_key gives them, of the code qualname names in
    source, and of the code that code makes, at any depth; empty when it
    names none. qualname is names from the module down joined by dots,
    naming defs and classes. Example: "Order.ship" gives ship's, both
    defs' for a property's getter and setter, and those of any lambda in
    them."""
    tree = ast.parse(source)
    return _made_by(tree, _found(tree, qualname.split(".")))


def _made_by(tree, roots):
    """The keys of the code of roots, nodes of tree, and of every scope
    whose code is made by code among them, at any depth. A scope's code is
    made by the code that evaluates it, so a generator expression in a
    def's default is made by the code around the def, not the def's."""
    evaluating = code_scopes(tree)
    kept = {code_key(node) for node in roots}
    for node in ast.walk(tree):
        if isinstance(node, SCOPES) and evaluating[node] in kept:
            kept.add(code_key(node))
    return frozenset(kept)


def code_scopes(tree):
    """{node: the key, as code_key gives it, of the code that evaluates
    it} for every node of tree, a module's: its innermost scope's, as
    SCOPES has them, the module's own for a node in none. A decorator, a
    default, a base or a generator expression's first iterable is
    evaluated by the code around its scope, not by the scope's own."""
    return _scoped(tree, SCOPES)


def flow_scopes(tree):
    """{node: the key, as code_key gives it, of the code whose flow runs
    it} for every node of tree, a module's: its innermost def's, the
    module's own for a node in none. Only a def's code has a flow of its
    own; a lambda's, a generator expression's and a class body's run in
    the flow of the code around them. Example: in def outer(): def
    inner(rate=1 if A else 2), the ternary is outer's."""
    return _scoped(tree, FLOWS)


def _scoped(tree, kinds):
    """{node: the key of the code of the innermost of kinds that runs it,
    or the module's} for every node of tree, as code_scopes and
    flow_scopes have them: one walk, so both read the code around a scope
    alike."""
    keyed = {}
    _scope(tree, code_key(tree), kinds, keyed)
    return keyed


def _scope(node, key, kinds, keyed):
    """Notes in keyed that node, run by the code of key, and everything
    under it, are run where _scoped has them for kinds."""
    keyed[node] = key
    own = code_key(node) if isinstance(node, kinds) else key
    outside = evaluated_outside(node)
    for child in ast.iter_child_nodes(node):
        if child not in outside:
            _scope(child, own, kinds, keyed)
    for child in outside:
        _scope(child, key, kinds, keyed)


def code_key(node):
    """The key of node's own code, a module's or a scope's as SCOPES has
    them: (name, first line), as Python names the code object, by its
    co_name and co_firstlineno. A module's code starts on line 1."""
    if isinstance(node, ast.Module):
        return MODULE_NAME, 1
    return getattr(node, "name", SCOPE_NAMES.get(type(node))), first_line(node)


def first_line(node):
    """The line Python starts node's code object at: its first decorator's,
    else its own."""
    return min(
        [
            node.lineno,
            *(
                decorator.lineno
                for decorator in getattr(node, "decorator_list", [])
            ),
        ]
    )


def evaluated_outside(node):
    """The parts of a def, class or lambda evaluated by the code around
    it: its decorators, its defaults, keyword-only ones too, and a class's
    bases and keywords."""
    if isinstance(node, ast.ClassDef):
        return [*node.decorator_list, *node.bases, *node.keywords]
    if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
        return [*node.decorator_list, *_defaults(node.args)]
    if isinstance(node, ast.Lambda):
        return _defaults(node.args)
    if isinstance(node, ast.GeneratorExp):
        return [node.generators[0].iter]
    return []


def _defaults(args):
    """The defaults of args, a def's or a lambda's arguments, positional
    then keyword-only, leaving out each keyword-only one with none."""
    return [*args.defaults, *filter(None, args.kw_defaults)]


def lacking(source, qualname, path):
    """What the file at path, of source, lacks of qualname: the deepest
    def or class it names, and the first name not under it. Example:
    "class Order in src/orders.py has no post"; "src/refunds.py has no
    Order" when not even the first name is there."""
    tree = ast.parse(source)
    parts = qualname.split(".")
    depth = next(
        depth
        for depth in range(len(parts))
        if not _found(tree, parts[: depth + 1])
    )
    if depth == 0:
        return f"{path} has no {parts[0]}"
    holder = _found(tree, parts[:depth])[0]
    kind = "class" if isinstance(holder, ast.ClassDef) else "def"
    return f"{kind} {'.'.join(parts[:depth])} in {path} has no {parts[depth]}"


def _found(node, parts):
    """The defs and classes under node that parts, names from node down,
    name; [node] itself when parts is empty."""
    if not parts:
        return [node]
    found = []
    for child in _defs(node):
        if child.name == parts[0]:
            found.extend(_found(child, parts[1:]))
    return found


def _defs(node):
    """The defs and classes directly under node, looking through any node
    that is neither, eg an if holding a def."""
    for child in ast.iter_child_nodes(node):
        if isinstance(child, DEFS):
            yield child
        else:
            yield from _defs(child)
