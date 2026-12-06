# Roadmap

Decisions covered now: `and`, `or`, the conditional expression,
`if`/`elif`/`else`, `match`, comprehension filters, `any` and `all`
called with a generator, and `for` and `while` loops, each pass and end
counted, a `while`'s from its test, in both modes. Each function's flow
has a row for every decision in it, and for each return and raise, as
each cuts a path short. An `assert` is not measured: it states what its
author holds can never be false, so no test can take its false paths.

Next:

- `next()` with a generator and a default, eg
  `next((o for o in orders if o.late), None)`: whether it found an item or
  gave the default.
