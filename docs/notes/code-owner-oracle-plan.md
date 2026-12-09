# Plan: a correct-by-construction code-owner oracle

## Context

test/compiled_owners.py is the oracle that test_d3c9a131
(test/test_within_methods.py) checks path_coverage's flow assignment
against: which flow (a def, or the module) runs each decision, as CPython's
compiled bytecode says. It finds owners by position OVERLAP of instructions
with the decision's whole node, then picks the innermost code and folds by a
NAME list (FOLDED) and CO_OPTIMIZED. That is a heuristic, and it is wrong:

Verified (dis -P, compile only, CPython 3.14.8):
- If/Match nodes span their bodies: a def in an if body is named owner
  (silently wrong with one def; "2 owners" with two).
- A def's `__annotate__` code has instructions at the WHOLE def span
  (`1:0-2:24`), body included: any annotated def with a body decision
  raises "2 owners".
- A filter `if y is None` has NO instruction inside its own span; its jump
  is at the element (`2:12-2:13`). So "containment in the test" alone fails.

Reported by an independent review, to be pinned by tests below:
- annotation scopes (`<generic parameters of X>`, TypeVar bound/default
  evaluators named after the param, type-alias values) are CO_OPTIMIZED and
  not in FOLDED, so counted as defs; a real `def __annotate__` (stdlib
  dataclasses.py, typing.py) is folded away by name.
- `(co_name, co_firstlineno)` collides: `def T[T: (a if b else c)]()`.
- module `__annotate__` is positioned at the first statement's span.
- the compiled-away fallback contains-tests the WHOLE def (decorators,
  defaults, annotations), not its body.
- `compile()` inherits the caller's `__future__` flags and -O level.

## Governing invariants

1. Flow rule (language, execution model): a decision belongs to the
   nearest FunctionDef/AsyncFunctionDef whose BODY holds it, else the
   module. Decorators, defaults, annotations, returns, type params and
   class bases are evaluated outside the def. Every code object that is
   not a def's body code folds into its parent.
2. Grammar (Python.asdl): no stmt, type_param or match_case is reachable
   from expr or pattern. So a decision's evaluated region can hold only
   Lambda, GeneratorExp, ListComp/SetComp/DictComp codes, all of which
   fold. Proven mechanically from `ast.<cls>._field_types`.
3. Code identity by construction, not by name: a code is the body code of
   def node N iff its parent loads it (LOAD_CONST) at exactly N's span and
   `co_name == N.name`; every code keyed by `id()`, never by
   (co_name, co_firstlineno). Ambiguity raises, never guesses.
4. Instruction positions are a CPython implementation detail, so the
   position facts the oracle relies on are VERIFIED over the whole stdlib,
   not assumed, and re-verified on each CPython upgrade.

## Design (test/compiled_owners.py, rewritten)

- Compile with `dont_inherit=True, optimize=0` explicitly.
- Answer: the owning def node's `(lineno, col_offset)`, or the module,
  instead of `(co_name, co_firstlineno)`. test_d3c9a131 compares def
  nodes, so key collisions cannot arise.
- Step A, identify codes: walk co_consts by id; record each code's
  LOAD_CONST position(s) in its parent (assert one shared position, as
  any()/all() and finally duplicate loads); mark body codes of each
  FunctionDef/AsyncFunctionDef by the rule in invariant 3; assert every def
  in the tree that is compiled (not dead) has exactly one body code.
  `fold(code)` walks parents to the nearest body code or the module.
  FOLDED, `_is_def`, `_holds_any`, `_running` and the MAKE_FUNCTION filter
  are removed.
- Step B, the region a decision is evaluated in, by node kind (a table;
  an unknown kind raises):
  If -> test; Match -> subject, each case's pattern and guard;
  BoolOp, IfExp, block Call -> the node; filter -> its enclosing
  comprehension node (a jump sits at the element).
  hits = codes with a complete-position instruction CONTAINED in the
  region; owner = the single element of {fold(h)} (unpack: invariant 2
  makes two impossible; a violation fails loudly).
- Step C, no hits (compiled away): the grammar owner by invariant 1, by an
  ancestor walk testing the def's BODY span, the node matched by type and
  span and asserted unique; a node outside every statement still raises
  "0 owners".

## Verification of invariants

- test (fast, CI): `_field_types` closure from ast.expr and ast.pattern
  never reaches ast.stmt, ast.type_param or ast.match_case.
- bin/check_owner_invariants.py (one-off and per CPython upgrade, -h with
  example): over every stdlib .py of the running interpreter, for every
  decision File.whole finds: owner resolved by Step B equals Step C's
  grammar owner; Step A's identity checks hold for every code; every
  zero-hit decision is classified; anything unclassified is listed. Batch
  rules: one result file per stdlib file in a run dir of its own,
  resumable, a file whose check breaks recorded as such, the run failing
  loudly at the end.

## Order (red-green)

1. Revert the unreviewed split of `_owner_of` and the "second of two defs"
   OWNED_SOURCES case (built on the overlap heuristic).
2. Red: OWNED_SOURCES cases for each finding above.
3. Red: the `_field_types` grammar test.
4. Green: the rewritten oracle (Steps A-C).
5. Run the stdlib check; resolve every disagreement before going on.
6. Rerun test_d3c9a131. Mismatches that remain are path_coverage bugs,
   not oracle bugs, each its own problem -> cause -> fix cycle:
   - header decisions (arg annotations, returns, type-param bounds and
     defaults) given to the def: `scopes.evaluated_outside`
     (src/path_coverage/scopes.py:166) omits them;
   - `if __debug__:` claimed as a decision but compiled to no branch
     (`static_truth`, manifest.py:507);
   - lazy or never-compiled annotation decisions claimed anyway;
   - runtime `(co_name, co_firstlineno)` key collisions in code_map.tables
     (code_map.py:286,294) and monitor.py:99.
7. Self path check: every new oracle function within max_paths 16 and its
   paths covered.

## Results (CPython 3.14.8)

- test/test_expression_grammar.py proves invariant 2 from
  `_field_types`, with a canary that the walk does reach statements
  below an if.
- bin/check_owner_invariants.py over the stdlib: 1871 files, 1866
  checked, 5 that Python itself refuses (bad syntax or coding cookie).
  39880 decisions: 0 naming two flows, 0 where the compiled flow and
  the grammar's differ. 3 decisions no instruction runs, each dead code
  the compiler drops: an `else` after a `try` that always raises
  (test_except_star.py:220), a `while 1:` after one that returns
  (test_peepholer.py:611), a def after a `return` (test_posix.py:1247).
- Code identity: name plus exact def span identifies every def's body
  code, except a `def __annotate__` with annotations of its own, which
  the oracle refuses (test_7b42c903).

Path_coverage bugs found (step 6), not fixed here; each needs its own
problem -> cause -> fix cycle:

- A decision in a def's header (an arg or return annotation, a type
  parameter's bound or default) is claimed, but is a row of NO flow.
  The compiler and the grammar both give it to the enclosing flow
  (module, for a top-level def).
- `if __debug__:` and a local annotation's decisions are claimed in the
  def's flow, but Python compiles no branch for either: paths no test
  can ever take.

## Scope

This plan changes only path-coverage/python's test/ and bin/, never its
src/path_coverage/, so it alone changes nothing a release ships. Each
path_coverage bug it surfaces is fixed in src/path_coverage/ in its own
change, proved against kosli-dev/server's ./bin/etuk per CLAUDE.md before
any release.
