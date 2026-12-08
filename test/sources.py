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
SIZE = (
    "def size(order):\n"
    "    match len(order['items']):\n"
    "        case 0:\n"
    "            return 'empty'\n"
    "        case 1 | 2:\n"
    "            return 'small'\n"
    "        case count if count > 10:\n"
    "            return 'large'\n"
    "        case _:\n"
    "            return 'medium'\n"
)

# A match with no wildcard, its first case guarded, returning None when no
# case is taken.
KIND_OPENING = (
    "def label(order):\n"
    "    match order.kind:\n"
    "        case 'gold' if order.big:\n"
    "            return 1\n"
    "        case 'silver':\n"
    "            return 2\n"
)

# KIND_OPENING, then a return after its match.
KIND = KIND_OPENING + "    return 3\n"

# A match inside a for loop's body.
FIRST_SMALL = (
    "def first_small(orders):\n"
    "    for order in orders:\n"
    "        match order.size:\n"
    "            case 1:\n"
    "                return order\n"
    "    return None\n"
)

# A match whose cases both raise, one inside an if on the same line,
# which Python compiles to a copy of each raise.
COPIED = (
    "def run(p0, p1, t):\n"
    "    match p0:\n"
    "        case True:\n"
    "            if p1: raise ValueError\n"
    "        case 2 | _:\n"
    "            raise ValueError\n"
    "    return t\n"
)

# A for over dicts whose body is an if adding the paid ones' amounts.
TOTAL = (
    "def total(orders):\n"
    "    amount = 0\n"
    "    for order in orders:\n"
    "        if order['paid']:\n"
    "            amount += order['amount']\n"
    "    return amount\n"
)

# A while whose test is an and, its body an if.
DRAIN = (
    "def drain(queue, limit):\n"
    "    taken = 0\n"
    "    while queue and taken < limit:\n"
    "        if queue.pop():\n"
    "            taken += 1\n"
    "    return taken\n"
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
SIZE_OF_N_OPENING = (
    "def size(n):\n    match n:\n        case 0:\n            return 'none'\n"
)

# paid, an and, as the function a cover keeps, then a blank line.
PAID_OPENING = (
    "def paid(order):\n    return order.paid and not order.refunded\n\n"
)

# PAID_OPENING, then first_paid, a for calling paid in its if.
FIRST_PAID_OPENING = PAID_OPENING + (
    "def first_paid(orders):\n"
    "    for order in orders:\n"
    "        if paid(order):\n"
    "            return order\n"
)

# fee, an if whose predicate is an and, its arm returning 5.
FEE_OPENING = (
    "def fee(order):\n    if order.big and order.new:\n        return 5\n"
)

# FEE_OPENING, then an else returning 7.
FEE_ELSE = FEE_OPENING + ("    else:\n        return 7\n")

# total_of, an if on pickup whose arm lowers total and returns it.
TOTAL_OF_OPENING = (
    "def total_of(order, total):\n"
    "    if order.pickup:\n"
    "        total -= 2\n"
    "        return total\n"
)

# save, an if on dry_run whose arm returns, then an if on not dry_run, so
# a path taking dry_run both ways is impossible.
SAVE = (
    "def save(record, dry_run, db, audit):\n"
    "    if dry_run:\n"
    "        print('would save', record)\n"
    "        return None\n"
    "    db.append(record)\n"
    "    if not dry_run:\n"
    "        audit.append(record)\n"
    "    return len(db)\n"
)

# ship's if logging order's id when log is verbose.
SHIP_LOGGING = "    if log.verbose:\n        log.lines.append(order['id'])\n"

# SHIP_LOGGING after # path: disable and the reason it is not analysed.
SHIP_LOGGING_DISABLED = (
    "    # path: disable\n    # reason: logging is not under test\n"
) + SHIP_LOGGING

# ship, an if on express, then SHIP_LOGGING between # path: disable and
# # path: enable, then a return.
SHIP_EXPRESS = (
    "def ship(order, log):\n"
    "    if order['express']:\n"
    "        order['days'] = 1\n"
    + SHIP_LOGGING_DISABLED
    + "    # path: enable\n"
    "    return order\n"
)

# ship, an assert whose test is an or and whose message is a conditional
# expression, then an if on order.rush whose arm returns, then a return.
SHIP_ASSERTED = (
    "def ship(order, strict):\n"
    "    assert order.paid or not strict, 'late' if order.rush else 'unpaid'\n"
    "    if order.rush:\n"
    "        return 'courier'\n"
    "    return 'post'\n"
)

# A ternary at the top, ship's while on an and, and a ternary in class Shop.
SHOP = (
    "RATE = 2 if FAST else 1\n"
    "def ship(order):\n"
    "    while order.paid and order.packed: break\n"
    "class Shop:\n"
    "    SIZE = 3 if BIG else 1\n"
)

# retry's for loop over BACKOFFS, its line declaring 0 items impossible,
# then its return; a test puts its BACKOFFS and def line before it.
BACKOFFS_LOOP = (
    "    for backoff in BACKOFFS:  # path: impossible 0 items\n"
    "        call(backoff)\n"
    "    return call\n"
)

# restock, a for loop whose body breaks on a sold-out item, else reorders
# a low one, then a return: 3 paths, as a break ends its pass.
RESTOCK = (
    "def restock(items, low):\n"
    "    for item in items:\n"
    "        if item.sold_out:\n"
    "            break\n"
    "        if item.count < low:\n"
    "            item.reorder()\n"
    "    return items\n"
)

# ship, whose default rate is a ternary the module's code evaluates as it
# runs the def, then a ternary in its body that a call of ship evaluates.
SHIP_RATE_DEFAULT = (
    "FAST = True\n"
    "def ship(fast, rate=2 if FAST else 1):\n"
    "    return rate if fast else 0\n"
)
