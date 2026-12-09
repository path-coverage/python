"""Which flow runs each decision, as Python's own compiler says: an oracle
for path_coverage's flows, independent of its reading of the tree.

A flow is a def's or the module's. A decision belongs to the nearest def
whose body holds it, else to the module: a def's decorators, defaults,
annotations and type parameters are evaluated outside it. The oracle asks
the compiled code which code runs the region a decision is evaluated in,
and folds every code that is no def's body into the code holding it. A
code is known as a def's body by its name and by where the code holding it
loads it, at exactly that def's span: never by a list of names or a flag,
which an annotation scope, eg a TypeVar's bound named T, would fool."""

import ast
import dis
import types

MODULE = ("module",)

DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)

# The node classes, neither expression nor statement, that join an
# expression to the expressions inside it, as the grammar has them.
JOINTS = (ast.arg, ast.arguments, ast.comprehension, ast.keyword)


def def_key(node):
    """The key owners gives the flow of node, a def: where it starts, which
    no other def of its source shares."""
    return ("def", node.lineno, node.col_offset)


def owners(text, nodes):
    """{decision: the key of the flow that runs it}, def_key of a def or
    MODULE, for each decision of nodes, {decision: its ast node}, in text
    compiled as a module. AssertionError for a node text holds none of."""
    source = Source(text)
    return {
        decision: source.owner(source.node(node))
        for decision, node in nodes.items()
    }


def span(node):
    """node's (line, end line, column, end column), as an instruction's
    position is laid out."""
    return (node.lineno, node.end_lineno, node.col_offset, node.end_col_offset)


class Source:
    """text parsed and compiled as a module, with each node's parent and
    each code's place: what owners asks about each decision."""

    def __init__(self, text):
        """text parsed, its nodes indexed by kind and span, and compiled as
        the import system compiles a module: inheriting no compiler flags
        from this one, and unoptimized, so asserts are kept."""
        self.tree = ast.parse(text)
        self.parents = {
            child: node
            for node in ast.walk(self.tree)
            for child in ast.iter_child_nodes(node)
        }
        self.spans = {}
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.expr, ast.stmt)):
                self.spans.setdefault((type(node), span(node)), []).append(node)
        top = compile(text, "k.py", "exec", dont_inherit=True, optimize=0)
        self.codes = _Codes(top, self.tree)

    def node(self, given):
        """The node of this source of given's kind and span: given itself
        when it was parsed from this text. AssertionError when there is
        none, as no flow runs a decision the source does not hold."""
        matches = self.spans.get((type(given), span(given)), [])
        if not matches:
            raise AssertionError(f"0 owners of {given!r}: not in the source")
        (node,) = matches
        return node

    def owner(self, node):
        """The key of the flow that runs node, a decision of this source:
        the one its compiled code names, or, when the compiler left it out,
        eg in the body of a while False, the one the grammar names."""
        flows = self.compiled(node)
        if not flows:
            return self.grammar(node)
        (flow,) = flows
        return flow

    def compiled(self, node):
        """The keys of the flows of the codes with an instruction inside the
        region node is evaluated in: none when the compiler left it out, and
        never more than one, as no def lies inside that region."""
        return {
            self.codes.flow(code)
            for code in self.codes.running(self.region(node))
        }

    def grammar(self, node):
        """The key of the flow the grammar gives node: the nearest def whose
        body holds it, else the module."""
        child = node
        while child is not self.tree:
            up = self.parents[child]
            # An ast node is equal to itself alone, so in finds child itself.
            if isinstance(up, DEFS) and child in up.body:
                return def_key(up)
            child = up
        return MODULE

    def region(self, node):
        """The spans that node, a decision, is evaluated in: an if's test; a
        match's subject, patterns and guards; else the outermost expression
        holding node, which only one flow evaluates, the grammar putting no
        def inside an expression. A filter's own span is not enough, as its
        jump is placed at the comprehension's element."""
        match node:
            case ast.If():
                parts = [node.test]
            case ast.Match():
                parts = [node.subject]
                for case in node.cases:
                    parts.append(case.pattern)
                    if case.guard is not None:
                        parts.append(case.guard)
            case ast.expr():
                parts = [self._outermost(node)]
            case _:
                raise AssertionError(f"no region for {node!r}")
        return [span(part) for part in parts]

    def _outermost(self, node):
        """The outermost expression holding node, an expression, passing
        through any of JOINTS, eg a comprehension's for, between two."""
        while True:
            up = self.parents[node]
            while isinstance(up, JOINTS):
                up = self.parents[up]
            if not isinstance(up, ast.expr):
                return node
            node = up


class _Codes:
    """Every code object of a module's compiled code, each known by its id:
    the code holding it, the def it is the body of, if any, and where its
    instructions are."""

    def __init__(self, top, tree):
        """top's codes, the defs of tree each matched to its body code by
        name and by where its holder loads it, and each instruction with a
        whole position indexed by its first line."""
        self.top = top
        self.parent = {}
        self.at_line = {}
        loads = {}
        waiting = [top]
        while waiting:
            code = waiting.pop()
            for each in dis.get_instructions(code):
                self._index(code, each, loads)
            for held in code.co_consts:
                if isinstance(held, types.CodeType):
                    self.parent[id(held)] = code
                    waiting.append(held)
        self.body = {}
        for node in ast.walk(tree):
            if isinstance(node, DEFS):
                for code in _body_codes(node, loads):
                    self.body[id(code)] = node

    def _index(self, code, instruction, loads):
        """Notes instruction, of code: where it is, when its position is
        whole, and, when it loads a code, where it loads it."""
        where = tuple(instruction.positions)
        if None in where:
            return
        self.at_line.setdefault(where[0], []).append((code, where))
        if instruction.opname == "LOAD_CONST" and isinstance(
            instruction.argval, types.CodeType
        ):
            key = (instruction.argval.co_name, where)
            loads.setdefault(key, {})[id(instruction.argval)] = (
                instruction.argval
            )

    def running(self, regions):
        """The codes with an instruction lying wholly inside any of regions,
        spans."""
        return [
            code
            for start, end_line, column, end_column in regions
            for line in range(start, end_line + 1)
            for code, (first, last, left, right) in self.at_line.get(line, [])
            if (start, column) <= (first, left)
            and (last, right) <= (end_line, end_column)
        ]

    def flow(self, code):
        """The key of the flow code's instructions belong to: the def whose
        body code is code, or the nearest holding code that is one, else
        MODULE."""
        while id(code) not in self.body:
            if code is self.top:
                return MODULE
            code = self.parent[id(code)]
        return def_key(self.body[id(code)])


def _body_codes(node, loads):
    """The body code of node, a def, in a list: the code of its name loaded
    at its span; none when the compiler left node out, eg after a return.
    AssertionError for two: a def named __annotate__ with annotations has
    two codes of that name loaded at its span, and which is its body the
    loads cannot tell."""
    codes = list(loads.get((node.name, span(node)), {}).values())
    if len(codes) > 1:
        raise AssertionError(
            f"{len(codes)} codes of def {node.name} at {span(node)}"
        )
    return codes
