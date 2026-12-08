"""Sources of Python code that more than one test file measures, each named
for what it defines, so every file tests the same text. A name ending in
_OPENING is the first lines of a function, which a test ends as it needs."""


def source_of(*lines):
    """The text of a source file of lines, each one line of code. It ends
    in a newline, as a file does. A test's source written so reads as the
    code it is."""
    return "\n".join(lines) + "\n"


# A match on a length: a literal case, an or-pattern, a guarded capture,
# then a wildcard.
SIZE = source_of(
    "def size(order):",
    "    match len(order['items']):",
    "        case 0:",
    "            return 'empty'",
    "        case 1 | 2:",
    "            return 'small'",
    "        case count if count > 10:",
    "            return 'large'",
    "        case _:",
    "            return 'medium'",
)

# A match with no wildcard, its first case guarded, returning None when no
# case is taken.
KIND_OPENING = source_of(
    "def label(order):",
    "    match order.kind:",
    "        case 'gold' if order.big:",
    "            return 1",
    "        case 'silver':",
    "            return 2",
)

# KIND_OPENING, then a return after its match.
KIND = KIND_OPENING + source_of("    return 3")

# A match inside a for loop's body.
FIRST_SMALL = source_of(
    "def first_small(orders):",
    "    for order in orders:",
    "        match order.size:",
    "            case 1:",
    "                return order",
    "    return None",
)

# A match whose cases both raise, one inside an if on the same line,
# which Python compiles to a copy of each raise.
COPIED = source_of(
    "def run(p0, p1, t):",
    "    match p0:",
    "        case True:",
    "            if p1: raise ValueError",
    "        case 2 | _:",
    "            raise ValueError",
    "    return t",
)

# A for over dicts whose body is an if adding the paid ones' amounts.
TOTAL = source_of(
    "def total(orders):",
    "    amount = 0",
    "    for order in orders:",
    "        if order['paid']:",
    "            amount += order['amount']",
    "    return amount",
)

# A while whose test is an and, its body an if.
DRAIN = source_of(
    "def drain(queue, limit):",
    "    taken = 0",
    "    while queue and taken < limit:",
    "        if queue.pop():",
    "            taken += 1",
    "    return taken",
)
# DRAIN's loops, {row's name: the names of the loops holding it}: the
# while's body is held by it; its test, first run before any pass, is not.
DRAIN_LOOPS = {
    "k.py:3:16": (),
    "k.py:4:8": ("k.py:3:4",),
    "k.py:6:4": (),
    "k.py:3:4": (),
}

# size, a match on n whose first case, 0, returns 'none'.
SIZE_OF_N_OPENING = source_of(
    "def size(n):",
    "    match n:",
    "        case 0:",
    "            return 'none'",
)

# paid, an and, as the function a cover keeps, then a blank line.
PAID_OPENING = source_of(
    "def paid(order):",
    "    return order.paid and not order.refunded",
    "",
)

# PAID_OPENING, then first_paid, a for calling paid in its if.
FIRST_PAID_OPENING = PAID_OPENING + source_of(
    "def first_paid(orders):",
    "    for order in orders:",
    "        if paid(order):",
    "            return order",
)

# fee, an if whose predicate is an and, its arm returning 5.
FEE_OPENING = source_of(
    "def fee(order):",
    "    if order.big and order.new:",
    "        return 5",
)

# FEE_OPENING, then an else returning 7.
FEE_ELSE = FEE_OPENING + source_of(
    "    else:",
    "        return 7",
)

# total_of, an if on pickup whose arm lowers total and returns it.
TOTAL_OF_OPENING = source_of(
    "def total_of(order, total):",
    "    if order.pickup:",
    "        total -= 2",
    "        return total",
)

# save, an if on dry_run whose arm returns, then an if on not dry_run, so
# a path taking dry_run both ways is impossible.
SAVE = source_of(
    "def save(record, dry_run, db, audit):",
    "    if dry_run:",
    "        print('would save', record)",
    "        return None",
    "    db.append(record)",
    "    if not dry_run:",
    "        audit.append(record)",
    "    return len(db)",
)

# ship's if logging order's id when log is verbose.
SHIP_LOGGING = source_of(
    "    if log.verbose:",
    "        log.lines.append(order['id'])",
)

# SHIP_LOGGING after # path: disable and the reason it is not analysed.
SHIP_LOGGING_DISABLED = (
    source_of(
        "    # path: disable",
        "    # reason: logging is not under test",
    )
    + SHIP_LOGGING
)

# ship, an if on express, then SHIP_LOGGING between # path: disable and
# # path: enable, then a return.
SHIP_EXPRESS = (
    source_of(
        "def ship(order, log):",
        "    if order['express']:",
        "        order['days'] = 1",
    )
    + SHIP_LOGGING_DISABLED
    + source_of(
        "    # path: enable",
        "    return order",
    )
)

# ship, an assert whose test is an or and whose message is a conditional
# expression, then an if on order.rush whose arm returns, then a return.
SHIP_ASSERTED = source_of(
    "def ship(order, strict):",
    "    assert order.paid or not strict, 'late' if order.rush else 'unpaid'",
    "    if order.rush:",
    "        return 'courier'",
    "    return 'post'",
)

# A ternary at the top, ship's while on an and, and a ternary in class Shop.
SHOP = source_of(
    "RATE = 2 if FAST else 1",
    "def ship(order):",
    "    while order.paid and order.packed: break",
    "class Shop:",
    "    SIZE = 3 if BIG else 1",
)

# retry's for loop over BACKOFFS, its line declaring 0 items impossible,
# then its return; a test puts its BACKOFFS and def line before it.
BACKOFFS_LOOP = source_of(
    "    for backoff in BACKOFFS:  # path: impossible 0 items",
    "        call(backoff)",
    "    return call",
)

# restock, a for loop whose body breaks on a sold-out item, else reorders
# a low one, then a return: 3 paths, as a break ends its pass.
RESTOCK = source_of(
    "def restock(items, low):",
    "    for item in items:",
    "        if item.sold_out:",
    "            break",
    "        if item.count < low:",
    "            item.reorder()",
    "    return items",
)

# ship, whose default rate is a ternary the module's code evaluates as it
# runs the def, then a ternary in its body that a call of ship evaluates.
SHIP_RATE_DEFAULT = source_of(
    "FAST = True",
    "def ship(fast, rate=2 if FAST else 1):",
    "    return rate if fast else 0",
)

# f, an if whose predicate is a conditional expression, its arm
# returning 1.
TERNARY_IF_OPENING = source_of(
    "def f(a, b):",
    "    if a if b else True:",
    "        return 1",
)

# FLAG, a global that flag declares as its first statement.
GLOBAL_FLAG_OPENING = source_of(
    "FLAG = None",
    "",
    "def flag(a, b):",
    "    global FLAG",
)
