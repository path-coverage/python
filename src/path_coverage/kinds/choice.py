"""A condition whose predicate picks an arm: a ternary, an if or a
comprehension's filter."""

from .. import decision_paths

# The predicate outcome on which each choice takes its then arm.
THEN_ON = {"ternary": True, "if": True, "filter": True}

# The names of the arms of each choice whose arms have no text to show: an
# if's are statements, a filter's are what it does to an item.
NAMED_ARMS = {
    "if": {"then": "then", "else": "else"},
    "filter": {"then": "keep", "else": "drop"},
}


class Choice:
    """A condition whose predicate picks an arm: a conditional expression
    (a ternary), an if statement, an elif being its else arm, or a
    comprehension's filter, whose then arm keeps an item."""

    OPERATORS = ("ternary", "if", "filter")

    def ways(self, node):
        """The ways node can be evaluated: each way of its predicate, then
        each way of the condition held by the arm that it picks, if that arm holds one;
        an if with no else arm picks none. Its value is that of no choice,
        so is None."""
        predicate, then_arm, *rest = node.operands
        else_arm = rest[0] if rest else None
        ways = []
        for outcomes, value in decision_paths.walk(predicate):
            arm = then_arm if value == THEN_ON[node.operator] else else_arm
            body = arm.body if arm else None
            if body is None:
                ways.append((outcomes, None))
                continue
            ways.extend(({**outcomes, **more}, None) for more, _ in decision_paths.walk(body))
        return ways

    def arm_label(self, arm, choice):
        """The name of one of its arms, of a condition named choice: then
        or else for an if's, as its text is statements; keep or drop for a
        filter's; ? or : for a ternary's, then its condition's operator, or
        its text for a plain arm."""
        if choice in NAMED_ARMS:
            return NAMED_ARMS[choice][arm["arm"]]
        mark = "?" if arm["arm"] == "then" else ":"
        body = arm["body"]
        return f"{mark} {body['operator'] if body else arm['text']}"

    def value(self, _operator, operands):
        """Its value in each column: its taken arm's body's, None for a
        plain arm or a column that took no arm."""
        arms = operands[1:]
        return [_taken_value(arms, column) for column in range(len(arms[0]["cells"]))]


def _taken_value(arms, column):
    """The value in column of the arm of arms that column took: its body's.
    It is None for a plain arm, or when column took no arm, as an if with no
    else arm does on its false path."""
    arm = next((arm for arm in arms if arm["cells"][column]), None)
    if arm is None or arm["body"] is None:
        return None
    return arm["body"]["cells"][column]
