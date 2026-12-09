# Concepts represented twice

A review, from 2026-12-09, of places where one concept has more than one
home. Each is a place two copies can drift apart. Not fixed yet.

## 1. Routes (on branch routed-mutant-tests)

To keep a run that asks for no routes exactly as it was,
`RoutedEvaluations` copies two pieces of code rather than sharing them:

- `RoutedEvaluations.flush` repeats `Evaluations.flush`'s loop, adding
  only the frame each action runs in.
- `frames.on_stack` repeats `frames.running`'s walk up the stack, with
  a different test and answer.

Sharing either means changing the code every event runs through when
routes are off. That is a cost to weigh, not a reason to keep two
copies: the choice between them is still to be made.
