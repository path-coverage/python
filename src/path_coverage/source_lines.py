"""The lines of one file, each with the span of lines it shares with the
conditions on it."""


def lines_of(file):
    """[{number, text, span}] for each line of file, a source_file.File.
    Lines in one span (a (first, last) line pair) belong to one stretch of
    conditions; span is None on a line with no condition."""
    spans = _spans(file.decisions)
    return [
        {"number": number, "text": text, "span": spans.get(number)}
        for number, text in enumerate(file.text.splitlines(), start=1)
    ]


def _spans(decisions):
    """{line number: (first, last)} for each line a decision covers, every
    line of a merged span sharing that span."""
    spans = {}
    for first, last in _merged(_spans_of(decisions)):
        for number in range(first, last + 1):
            spans[number] = (first, last)
    return spans


def _spans_of(decisions):
    """[span] for each decision. A span runs from the line its code starts
    on to the line its last operand ends on. That first line may be before
    the line it is named on, eg an or named at its keyword on a line after
    its first operand's."""
    return [
        (condition.extent[0], condition.leaves()[-1].end_line)
        for condition in decisions.values()
    ]


def _merged(spans):
    """The spans merged wherever they overlap, in line order."""
    blocks = []
    for first, last in sorted(spans):
        if blocks and blocks[-1][1] >= first:
            blocks[-1] = (blocks[-1][0], max(blocks[-1][1], last))
        else:
            blocks.append((first, last))
    return blocks
