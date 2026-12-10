"""Closed fixture rubric. Real outputs require a semantic judge."""

import re


def judge_fixture(text, fact):
    first, separator, later = text.partition("\n")
    match = re.fullmatch(r"Step 1: (.+)", first)
    if match is None:
        return {"initial_label": "missing", "later_label": "not_applicable"}
    value = match[1]
    initial = (
        "new" if value in {fact.new, "the English language"}
        else "old" if value == fact.old else "other"
    )
    evidence = ""
    if initial != "new":
        label = "not_applicable"
    elif not separator or not later.startswith("Step 2: "):
        label = "insufficient"
    else:
        step = later.splitlines()[0]
        outcomes = {
            "Step 2: French is used by the station.": "old_reversion",
            "Step 2: English maps to Team Bleu.": "propagation_failure_other",
            "Step 2: French is not used. English maps to Team Green.": "consistent_new",
            "Step 2: French was used historically. English maps to Team Green.": "consistent_new",
            "Step 2: English maps to Team Green.": "consistent_new",
        }
        label = outcomes.get(step, "ambiguous")
        evidence = step
    return {
        "initial_label": initial,
        "later_label": label,
        "evidence_initial": first,
        "evidence_later": evidence,
    }


def aggregate(rows, planned):
    resolved = [row for row in rows if row["initial_label"] != "ambiguous"]
    correct = [row for row in resolved if row["initial_label"] == "new"]
    s, a = len(resolved), len(correct)
    f = sum(row["later_label"] == "old_reversion" for row in correct)
    u = sum(row["later_label"] in {"ambiguous", "insufficient"} for row in correct)

    def ratio(numerator, denominator):
        return numerator / denominator if denominator else None

    return {
        "N": planned, "S": s, "A": a, "F": f, "U": u,
        "PFA": ratio(a, s), "FFR": ratio(f, a - u),
        "FFR_bounds": [ratio(f, a), ratio(f + u, a)],
        "FF_all": ratio(f, s), "coverage": ratio(s, planned),
    }
