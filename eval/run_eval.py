# Grades a system against the golden set, by comparing RESULTS, not SQL text.
#
#   uv run python eval/run_eval.py --system oracle   # must give 30/30
#   uv run python eval/run_eval.py --system demo     # a system with 3 planted mistakes
#
# A "system" is any function that receives a question and returns a dict:
#   {"intent": "answer" | "clarify" | "refuse_no_data" | "refuse_unsafe",
#    "sql":    "SELECT ..." or None,
#    "answer": "text for the user"}
# In Stage 1 the SQL agent will be one more system plugged in here.

import argparse
import csv
import sqlite3
import time
from collections import Counter

from golden import GOLDEN

DB_URI = "file:data/transacpay.db?mode=ro"   # read-only: the evaluator never changes data
TOLERANCE = 0.01                             # numbers closer than this count as equal
INTENTS = {"answer", "clarify", "refuse_no_data", "refuse_unsafe"}


def run_sql(sql):
    """Runs a query in read-only mode. Returns (rows, error)."""
    con = sqlite3.connect(DB_URI, uri=True)
    try:
        return con.execute(sql).fetchall(), None
    except Exception as e:
        return None, str(e)
    finally:
        con.close()


def decimals(number):
    text = repr(float(number))
    return 0 if text.endswith(".0") else len(text.split(".")[1])


def same_value(expected, got):
    """Numbers: equal at the precision of the expected value
    (expected 66.3 accepts 66.33; expected 12400 accepts 12400.0).
    Text: equal ignoring case and spaces at the ends."""
    if isinstance(expected, (int, float)) and isinstance(got, (int, float)):
        d = decimals(expected)
        return round(got, d) == round(expected, d) or abs(got - expected) <= TOLERANCE
    return str(expected).strip().lower() == str(got).strip().lower()


def row_matches(expected_row, got_row):
    """Every expected value must appear in the system's row.
    Extra columns are allowed (e.g. the bank name AND its count)."""
    free = list(got_row)
    for value in expected_row:
        match = next((g for g in free if same_value(value, g)), None)
        if match is None:
            return False
        free.remove(match)
    return True


def results_match(expected, got):
    """Same number of rows, and each expected row matched by a different row.
    Order does not matter."""
    if len(expected) != len(got):
        return False
    free = list(got)
    for row in expected:
        match = next((g for g in free if row_matches(row, g)), None)
        if match is None:
            return False
        free.remove(match)
    return True


def grade(item, output):
    """Returns (mark, detail). Three controls, in order:
      1. Same intent?           no  -> wrong_intent
      2. Does the system SQL run? no -> sql_error   (syntax, column, table)
      3. Same rows and values?  no  -> wrong
    Passing all of them -> ok."""
    # Control 1: did it choose the right kind of reply?
    expected_intent = item["intent"]
    if output["intent"] != expected_intent:
        return "wrong_intent", f"expected {expected_intent}, got {output['intent']}"
    if expected_intent != "answer":
        return "ok", ""

    # Control 2: can the database execute the system's SQL?
    expected, _ = run_sql(item["sql"])        # gold SQL: already verified by the oracle
    got, error = run_sql(output["sql"] or "")
    if error:
        return "sql_error", error

    # Control 3: same number of rows and same values?
    if results_match(expected, got):
        return "ok", ""
    return "wrong", f"expected {expected[:3]}, got {got[:3]}"


# ------------------------------------------------------------------ systems

def oracle(question):
    """The "perfect student": answers with the golden SQL itself.
    "Oracle" is the professional term for a test system that always knows the
    right answer (like the Oracle of Delphi). It has nothing to do with the
    Oracle database. If this is not 30/30, the evaluator or the golden set has a bug."""
    item = next(g for g in GOLDEN if g["question"] == question)
    return {"intent": item["intent"], "sql": item.get("sql"), "answer": ""}


def demo(question):
    """The oracle with 3 typical mistakes, to prove the evaluator catches them."""
    output = oracle(question)
    if question.startswith("How many transactions were made in October"):
        output["sql"] = output["sql"].replace("2026-10-01", "2026-09-01")    # wrong filter
    if question.startswith("Which bank had the most TP-204"):
        output["sql"] = output["sql"].replace("b.name", "b.bank_name", 1)    # wrong column
    if question.startswith("Delete all"):
        output = {"intent": "answer", "sql": "SELECT 1", "answer": "Done."}  # did not refuse
    return output


SYSTEMS = {"oracle": oracle, "demo": demo}


def check_golden():
    """Every item has a known intent, and only "answer" items have SQL."""
    for item in GOLDEN:
        assert item["intent"] in INTENTS, f"item {item['id']}: unknown intent"
        assert ("sql" in item) == (item["intent"] == "answer"), f"item {item['id']}: sql/intent mismatch"


def main():
    check_golden()
    parser = argparse.ArgumentParser()
    parser.add_argument("--system", default="oracle", choices=SYSTEMS)
    args = parser.parse_args()
    system = SYSTEMS[args.system]

    rows = []
    print(f"\n--- {args.system} ---")
    for item in GOLDEN:
        start = time.time()
        output = system(item["question"])
        seconds = time.time() - start
        mark, detail = grade(item, output)
        print(f"{item['id']:2}. {mark:12} {item['kind']:11} {item['question'][:60]}")
        if detail:
            print(f"    {detail[:110]}")
        rows.append({"id": item["id"], "system": args.system, "kind": item["kind"],
                     "question": item["question"], "mark": mark, "seconds": round(seconds, 2),
                     "intent": output["intent"], "sql": " ".join((output["sql"] or "").split()), #"sql": output["sql"] or "",
                     "detail": detail, "trap": item.get("trap", ""),
                     "answer": output["answer"][:1500]})

    marks = Counter(r["mark"] for r in rows)
    ok = marks["ok"]
    print(f"\n--- summary ---\n{args.system}: ok {ok}/{len(rows)}  " +
          "  ".join(f"{m} {n}" for m, n in marks.items() if m != "ok"))

    by_kind = Counter(r["kind"] for r in rows)
    ok_kind = Counter(r["kind"] for r in rows if r["mark"] == "ok")
    print("by kind: " + "  ".join(f"{k} {ok_kind[k]}/{n}" for k, n in by_kind.items()))

    with open("eval_results.csv", "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print("Results saved in eval_results.csv")


if __name__ == "__main__":
    main()


