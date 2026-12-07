"""Find the defects in a docstring that make it hard to read.

Usage: .venv/bin/python bin/docstring_verdicts.py [-h] <file>...

Prints each problem in the text of each file as <file>: <problem>, and exits
1; with none, it prints nothing and exits 0. With no file, it prints this help
and exits 2. Check a draft docstring this way before writing it into a source
file. Run it from the repo root, with a Python that has spaCy.

Options:
  -h    Show this help

Example:
  .venv/bin/python bin/docstring_verdicts.py draft.txt
"""

import re
import sys
from pathlib import Path

import spacy
from spacy.lang.char_classes import ALPHA, HYPHENS
from spacy.util import compile_infix_regex

MAX_SENTENCE_WORDS = 40
MAX_SUBJECT_WORDS = 15
# A dot inside a word, as in set_env_policies.py, ends no sentence.
SENTENCE_END = re.compile(r"(?<=[.?!])\s+")
# Parsed apart, so the parser never reads a subject across a clause boundary.
CLAUSE_END = re.compile(r"[;:]\s+")
# A blank line ends a paragraph, and a Markdown list item starts a line with
# -, * or a number and a dot.
UNIT_BREAK = re.compile(r"\n\s*\n|\n\s*(?:[-*]|\d+\.)\s+")
RELATIVE_WORDS = {"that", "which", "who", "whom", "whose"}

nlp = spacy.load("en_core_web_sm")
# Split at its hyphen, a word like re-raises parses as a clause of its own.
LETTER_HYPHEN_LETTER = r"(?<=[{a}0-9])(?:{h})(?=[{a}])".format(
    a=ALPHA, h=HYPHENS
)
nlp.tokenizer.infix_finditer = compile_infix_regex(
    [infix for infix in nlp.Defaults.infixes if infix != LETTER_HYPHEN_LETTER]
).finditer


def docstring_problems(docstring):
    """A message for each defect in the docstring; empty when it has none."""
    return [
        problem
        for unit in UNIT_BREAK.split(docstring)
        for problem in _unit_problems(unit)
    ]


def _unit_problems(unit):
    """The defects in one stretch of prose: a paragraph or a Markdown list
    item."""
    clauses = CLAUSE_END.split(" ".join(unit.split()))
    return _long_sentences(unit) + [
        problem
        for clause in clauses
        for problem in _tortuous_subjects(nlp(clause))
    ]


def _long_sentences(docstring):
    """A message for each sentence over MAX_SENTENCE_WORDS words."""
    counts = (
        len(sentence.split()) for sentence in SENTENCE_END.split(docstring)
    )
    return [
        f"a sentence of {count} words, over the {MAX_SENTENCE_WORDS} allowed"
        for count in counts
        if count > MAX_SENTENCE_WORDS
    ]


def _tortuous_subjects(doc):
    """A message for each subject that keeps a reader waiting for its verb, or
    hides a clause with no word to say one starts."""
    problems = []
    for subject in (token for token in doc if token.dep_ == "nsubj"):
        start, verb = subject.left_edge.i, subject.head.i
        words = [token for token in doc[start:verb] if not token.is_punct]
        if len(words) > MAX_SUBJECT_WORDS:
            problems.append(
                f"a subject of {len(words)} words before its verb: "
                f"'{doc[start : verb + 1].text}'"
            )
        if any(_bare_relative(token) for token in subject.subtree):
            problems.append(
                "a subject holding a clause with no that or which: "
                f"'{doc[start : subject.right_edge.i + 1].text}'"
            )
    return problems


def _bare_relative(token):
    """Whether token heads a relative clause that no relative word opens, as in
    'the enable the scheduler refuses'."""
    return token.dep_ == "relcl" and not any(
        word.lower_ in RELATIVE_WORDS for word in token.subtree
    )


def main(argv):
    """Print each problem in each named file's text; return 1 if there is
    any, 0 if none."""
    if argv in ([], ["-h"]):
        print(__doc__)
        return 0 if argv else 2
    problems = [
        f"{path}: {problem}"
        for path in argv
        for problem in docstring_problems(Path(path).read_text())
    ]
    for problem in problems:
        print(problem)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
