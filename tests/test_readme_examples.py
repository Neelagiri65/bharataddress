"""The README examples for pincode forms, the state gazetteer, contradictions
and the validator are run as doctests, so they cannot drift from the code.

Only the blocks between ``<!-- readme-examples:start -->`` and
``<!-- readme-examples:end -->`` are run. Other README sections are not marked
(some need optional extras or describe modules tested elsewhere).
"""
from __future__ import annotations

import doctest
import re
from pathlib import Path

README = Path(__file__).resolve().parents[1] / "README.md"
BLOCK_RE = re.compile(r"<!-- readme-examples:start -->(.*?)<!-- readme-examples:end -->", re.DOTALL)


def test_marked_readme_examples_reproduce_exactly():
    blocks = BLOCK_RE.findall(README.read_text(encoding="utf-8"))
    assert len(blocks) >= 2
    parser = doctest.DocTestParser()
    runner = doctest.DocTestRunner(optionflags=0)
    examples = 0
    for number, block in enumerate(blocks):
        # A closing code fence would be read as expected output; blank it.
        block = re.sub(r"(?m)^```.*$", "", block)
        test = parser.get_doctest(block, {}, f"README block {number}", str(README), 0)
        examples += len(test.examples)
        runner.run(test)
    assert examples >= 25
    assert runner.failures == 0, f"{runner.failures} README example(s) did not reproduce"
