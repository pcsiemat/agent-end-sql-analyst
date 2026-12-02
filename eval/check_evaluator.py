# Tests for the comparison rules of run_eval.py.
# Before trusting a grader, check that it grades well.
#
#   uv run python eval/check_evaluator.py

from run_eval import results_match

CASES = [
    # (expected rows, system rows, should match?, what it tests)
    ([("Banco Litoral",)], [("Banco Litoral", 242)], True, "extra column is allowed"),
    ([("a", 1), ("b", 2)], [("b", 2.004), ("a", 1)], True, "order does not matter"),
    ([("a",)], [("a",), ("b",)], False, "an extra row is wrong"),
    ([(66.3,)], [(66.33,)], True, "more decimals than expected is fine"),
    ([(66.3,)], [(67.1,)], False, "a different number is wrong"),
    ([(3845328.63,)], [(3845300.0,)], False, "money must be exact to the cent"),
    ([(12400,)], [(12400.0,)], True, "12400 and 12400.0 are the same"),
    ([(19,)], [("19",)], True, "a number returned as text still matches"),
    ([("Lima",)], [(" lima ",)], True, "text ignores case and outer spaces"),
]

failures = 0
for expected, got, should_match, name in CASES:
    result = results_match(expected, got)
    status = "ok  " if result == should_match else "FAIL"
    failures += result != should_match
    print(f"{status} {name}")

print(f"\n{len(CASES) - failures}/{len(CASES)} rules work as expected")
