"""Write a decision brief from engine output. Fixed sentences, no AI, no new calculations.

Every fact carries the source references behind it. The brief compares options
and never chooses one: the decision and its owner are left for a person.
"""
import argparse
import re
import sys

import scenario
from engine import simulate
from recovery import compare

ASSUMPTIONS = (
    "All data is fictional, including costs. Nothing has been ordered or scheduled.",
    "Durations are calendar days. Weekends, shifts and shared equipment are not modeled.",
    "Capacity is unlimited, so real dates could be later.",
    "Units are never converted, and partly filled demands count as short.",
)


def fact(text, refs=()):
    return dict(text=text if text.endswith(".") else text + ".", refs=list(dict.fromkeys(x for r in refs if r for x in r.split(", "))))


def days(n):
    return f"{n} day" if n == 1 else f"{n} days"


def outcome(d):
    if d["forecast"] is None:
        return f"{d['name']} has no date"
    return f"{d['name']} is {days(d['late'])} late" if d["late"] else f"{d['name']} is on time"


def causes(node):
    """What stops a node, one fact per blocker."""
    return [fact(e["note"], [e["ref"]]) for e in node["evidence"] if e["column"] != "due"]


def write(inputs, result, options, imported, signed):
    nodes = result["nodes"]
    due = sorted((n for n in nodes if n["due"]), key=lambda n: n["id"])
    work = [n for n in nodes if not n["due"] and not n["inbound"]]
    commitments = []
    for n in due:
        refs = [e["ref"] for e in n["evidence"]]
        if n["forecast"] is None:
            commitments += [fact(f"{n['name']} has no forecast date. It is due {n['due']}.", [n["source"]]), *causes(n)]
        else:
            gap = f"{days(n['late'])} after" if n["late"] else f"{days((n['due'] - n['forecast']).days)} before" if n["due"] > n["forecast"] else "the same day as"
            commitments.append(fact(f"{n['name']} is forecast for {n['forecast']}, {gap} its due date of {n['due']}. Driven by {' → '.join(n['path'])}.", refs))
    proceed = [fact(f"{n['name']} keeps its date and finishes {n['forecast']}.", [n["source"]]) for n in work if n["status"] == "Stable"]
    proceed += [fact(f"{n['name']} can still go ahead, finishing {days(n['slip'])} later on {n['forecast']}.", [n["source"]]) for n in work if n["status"] == "Shifted"]
    stopped = [fact(f"{n['name']} cannot be dated. Status: {n['status']}.", [e["ref"] for e in n["evidence"]]) for n in work if n["forecast"] is None]

    choices = []
    best = [o for o in options["options"] if o["id"] in options["cheapest"]]
    choices.append(fact("Lowest cost that meets every promise: " + " or ".join(f"{o['name']}, {o['cost']} {o['currency']}" for o in best) + "."
                        if best else "No option meets every promise."))
    for o in options["options"]:
        refs = [a["ref"] for a in o["actions"]]
        label = f"{o['name']}, {o['cost']} {o['currency']}: "
        if o["feasible"]:
            choices.append(fact(label + "; ".join(outcome(d) for d in o["deliveries"]) + ".", refs))
        else:
            choices.append(fact(label + "not possible. " + "; ".join(r["message"] for r in o["reasons"]) + ".", refs + [x for r in o["reasons"] for x in r["refs"]]))

    unsure = []
    if imported and imported["quarantined"]:
        unsure.append(fact(f"Supplier rows quarantined and not used: {len(imported['quarantined'])}.", [q["ref"] for q in imported["quarantined"]]))
    for s in result["materials"]["supplies"]:
        if s["reasons"]:
            unsure.append(fact(f"{s['id']} is not usable: " + "; ".join(r["message"] for r in s["reasons"]) + ".", [s["ref"]]))
    for r in result["materials"]["reservations"]:
        if r["reasons"]:
            unsure.append(fact(f"Reservation {r['id']} covers nothing: " + "; ".join(x["message"] for x in r["reasons"]) + ".", [r["ref"]]))
    if signed:
        odd = [e["ref"] for e in signed["events"] if e["status"] == "quarantined"]
        if odd:
            unsure.append(fact(f"Quality events quarantined: {len(odd)}.", odd))
        unsure.append(fact("If a newer quality event has not arrived, nothing here can show it."))
    elif inputs["hold"]:
        unsure.append(fact("The QA hold is simulated and unsigned.", ["witness.json"]))
    else:
        unsure.append(fact("Quality events were not included in this scenario."))

    return [
        dict(title="Commitments", facts=commitments),
        dict(title="Work that can proceed", facts=proceed or [fact("No operation has a date.")]),
        dict(title="Work that is stopped", facts=stopped or [fact("No operation is stopped.")]),
        dict(title="Options", facts=choices),
        dict(title="Open questions", facts=unsure),
        dict(title="Assumptions", facts=[fact(a) for a in ASSUMPTIONS]),
    ]


def describe(inputs):
    return [
        ("Purchase order", inputs["order"]), ("Delay", days(inputs["delay"])),
        ("QA holds", "Simulated hold" if inputs["hold"] else "None" if inputs["witness"] is None else f"First {inputs['witness']} signed events"),
        ("Supplier dates", f"Imported batch {inputs['import_snapshot']}" if inputs["source"] == "import" else "Curated plan"), ("Material check", "On"),
    ]


def markdown(brief):
    """Labels come from data files, so nothing in them may act as markup."""
    safe = lambda v: re.sub(r"([\\`*_\[\]<>|#&])", r"\\\1", " ".join(str(v).split()))
    code = lambda v: "`" + " ".join(str(v).replace("`", "'").split()) + "`"
    out = ["# Decision brief", "", "Fictional data. Not for operational use.", ""]
    out += [f"- {k}: {safe(v)}" for k, v in brief["scenario"]]
    for s in brief["sections"]:
        out += ["", f"## {s['title']}", ""]
        out += [f"- {safe(f['text'])}" + (f" Sources: {', '.join(map(code, f['refs']))}" if f["refs"] else "") for f in s["facts"]]
    out += ["", "## Decision", "", "- Owner:", "- Decision:", "- Date:", "", "## Reproduce", "",
            f"- Input files: {code(brief['files'])}", f"- Engine: {code(brief['engine'])}",
            "- The same files, engine and scenario settings always give this brief."]
    return "\n".join(out) + "\n"


def build(inputs, files=None):
    """Everything comes from one copy of the files, so the file ID matches the text."""
    files = files or scenario.read_files()
    inputs = {**inputs, "materials": True, "option": None}
    with scenario.laid_out(inputs, files) as (base, imported, signed):
        where = dict(imported=imported, root=base / "data", stock=base / "stock", signed=signed)
        result = simulate(inputs["order"], inputs["delay"], inputs["hold"], materials=True, **where)
        options = compare(inputs["order"], inputs["delay"], inputs["hold"], recovery=base / "recovery", **where)
    brief = dict(scenario=describe(inputs), sections=write(inputs, result, options, imported, signed),
                 files=scenario.snapshot_id(files), engine=scenario.engine_version())
    return dict(brief, markdown=markdown(brief))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description="Print a decision brief as Markdown")
    p.add_argument("--order", default="PO-71")
    p.add_argument("--delay", type=int, default=14)
    p.add_argument("--hold", action="store_true", help="use the simulated QA hold")
    p.add_argument("--events", type=int, help="use this many signed events")
    a = p.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    try:
        print(build(dict(order=a.order, delay=a.delay, hold=a.hold, source="curated", import_snapshot=None, witness=a.events))["markdown"], end="")
    except ValueError as exc:
        p.error(str(exc))
