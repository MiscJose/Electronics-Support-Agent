"""Retrieval hit-rate check: does a correct manual section land in the top 3?

Run:  docker compose run --build --rm backend python -m evaluation.retrieval_eval

Two scores:
- any:  at least one acceptable section is in the top 3.
- all needed: for cases that need two facts ("needed" lists groups of sections), every group has a
  section in the top 3.

A case with an empty "acceptable" list has no correct section. It is printed for inspection and left
out of the scores. Errors are counted separately from misses.
"""
import json
import os
import sys
from collections import Counter
from pathlib import Path

import psycopg2

from tools.search_manual import search_manual

CASES_FILE = Path(__file__).parent / "retrieval_cases.json"


def load_catalog():
    """Return {product name: (product_id, set of indexed headings)}."""
    conn = psycopg2.connect(os.getenv("DATABASE_URL"))
    try:
        with conn.cursor() as cur:
            cur.execute(
                "SELECT p.name, p.product_id, m.heading "
                "FROM products p LEFT JOIN manual_sections m USING (product_id)"
            )
            rows = cur.fetchall()
    finally:
        conn.close()
    catalog = {}
    for name, product_id, heading in rows:
        _, headings = catalog.setdefault(name, (product_id, set()))
        if heading:
            headings.add(heading)
    return catalog


def check_labels(cases, catalog):
    # A mistyped label would silently count as a miss, so check labels first.
    for case in cases:
        if case["product"] not in catalog:
            sys.exit(f"case {case['id']}: unknown product {case['product']!r}")
        labels = set(case["acceptable"]).union(*case.get("needed", []))
        unknown = labels - catalog[case["product"]][1]
        if unknown:
            sys.exit(f"case {case['id']}: headings not indexed for {case['product']}: {sorted(unknown)}")


def main():
    cases = json.loads(CASES_FILE.read_text(encoding="utf-8"))
    catalog = load_catalog()
    check_labels(cases, catalog)

    total, hits = Counter(), Counter()  # per product, for the "any" score
    needed_total = needed_hits = errors = no_answer = 0
    for case in cases:
        product = case["product"]
        try:
            got = [r["heading"] for r in search_manual(case["question"], catalog[product][0])]
        except Exception as e:  # an API or DB failure is not a retrieval miss
            errors += 1
            print(f"ERROR  #{case['id']} {case['question']}")
            print(f"       {type(e).__name__}: {e}")
            continue

        if not case["acceptable"]:
            status = "n/a"
            no_answer += 1
        else:
            total[product] += 1
            found = any(h in case["acceptable"] for h in got)
            hits[product] += found
            status = "HIT" if found else "MISS"
        if "needed" in case:
            needed_total += 1
            complete = all(any(h in got for h in group) for group in case["needed"])
            needed_hits += complete
            if not complete and status == "HIT":
                status = "PART"

        print(f"{status:<6} #{case['id']} [{product}] {case['question']}")
        print(f"       top 3: {got}")
        if status in ("MISS", "PART"):
            print(f"       wanted: {case.get('needed') or case['acceptable']}")

    print()
    for product in sorted(total):
        print(f"{product:<30} {hits[product]}/{total[product]}")
    answerable, found = sum(total.values()), sum(hits.values())
    rate = f"{found / answerable:.0%}" if answerable else "n/a"
    print(f"\nAny acceptable section in the top 3: {found}/{answerable} ({rate}).")
    print(f"All needed sections in the top 3:    {needed_hits}/{needed_total}.")
    print(f"Errors: {errors} (not counted as misses). No-answer questions, for inspection only: {no_answer}.")
    if errors:
        sys.exit(1)


if __name__ == "__main__":
    main()
