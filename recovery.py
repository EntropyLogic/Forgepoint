"""Compare fictional recovery options for one scenario. Nothing is purchased.

Every option runs through the same engine and material rules as the plan, so
none can skip a QA hold, a unit check or a revision check.
"""
import json
import re
from datetime import date
from decimal import Decimal
from pathlib import Path

from engine import DATA, START, simulate
from materials import STOCK, ConfigError, combined, neat, read_tables

RECOVERY = Path(__file__).parent / "recovery"
CURRENCY = "USD"
COLUMNS = {
    "options.csv": ["id", "name"],
    "expedites.csv": ["option", "order", "days", "earliest", "cost", "currency"],
    "purchases.csv": ["id", "option", "demand", "part", "revision", "qty", "unit", "eta", "cost", "currency"],
    "transfers.csv": ["id", "option", "lot", "demand", "qty", "unit", "cost", "currency"],
}


def read_day(ref, text):
    try:
        day = date.fromisoformat(text)
    except ValueError:
        day = None
    if not day or day.isoformat() != text or day < START:
        raise ConfigError(f"{ref}: dates must be YYYY-MM-DD and not before the planning start")
    return day


def read_options(root=RECOVERY):
    """Return each option with its actions. Any malformed row stops the comparison."""
    tables, digests = read_tables(root, COLUMNS)
    options = {}
    for ref, row in tables["options.csv"]:
        if not row["id"].strip() or not row["name"].strip() or row["id"] in options or row["id"] == "WAIT":
            raise ConfigError(f"{ref}: option needs a unique ID and a name")
        options[row["id"]] = dict(id=row["id"], name=row["name"], ref=ref, costs=[], expedites={}, purchases=[], claims=[])
    seen = set()
    for name in ("expedites.csv", "purchases.csv", "transfers.csv"):
        for ref, row in tables[name]:
            option = options.get(row["option"])
            if not option:
                raise ConfigError(f"{ref}: unknown option {row['option'] or '(blank)'}")
            if not re.fullmatch(r"\d{1,9}(\.\d{2})?", row["cost"], re.ASCII) or row["currency"] != CURRENCY:
                raise ConfigError(f"{ref}: cost must be a plain {CURRENCY} amount")
            if name == "expedites.csv":
                if row["order"] in option["expedites"] or not re.fullmatch(r"[1-9]\d?", row["days"], re.ASCII):
                    raise ConfigError(f"{ref}: expedite an order once per option, by 1 to 99 days")
                option["expedites"][row["order"]] = dict(ref=ref, days=int(row["days"]), earliest=read_day(ref, row["earliest"]))
                label = f"Expedite {row['order']} by up to {row['days']} days"
            else:
                if not row["id"].strip() or row["id"] in seen:
                    raise ConfigError(f"{ref}: action ID must be unique")
                seen.add(row["id"])
                if name == "purchases.csv":
                    read_day(ref, row["eta"])
                    option["purchases"].append((ref, row))
                    source, label = row["id"], f"Buy {row['qty']} {row['unit']} of {row['part']} rev {row['revision'] or '(blank)'}, arriving {row['eta']}"
                else:
                    source, label = row["lot"], f"Use {row['qty']} {row['unit']} from {row['lot']}"
                option["claims"].append((ref, dict(id=row["id"], demand=row["demand"], source=source, qty=row["qty"], unit=row["unit"])))
            option["costs"].append(dict(ref=ref, label=label, raw=row["cost"], cost=neat(Decimal(row["cost"]))))
    for option in options.values():
        if not option["costs"]:
            raise ConfigError(f"{option['ref']}: option has no actions")
    return list(options.values()), combined(digests)


def problems(option, result):
    """Why an option cannot be carried out as written."""
    out = []
    nodes = {n["id"]: n for n in result["nodes"]}
    for order, x in option["expedites"].items():
        node = nodes.get(order)
        if not node or not node["inbound"]:
            raise ConfigError(f"{x['ref']}: unknown order {order}")
        if not node["eta"]:
            out.append(dict(code="NO_DATE", message=f"{order} has no accepted arrival date to improve", refs=[x["ref"]]))
        elif x["gain"] == 0:
            out.append(dict(code="NO_GAIN", message=f"{order} already arrives by {node['forecast']}. The earliest expedited date is {x['earliest']}", refs=[x["ref"]]))
    mine = {ref for ref, _ in option["claims"]}
    supplies = {}
    for s in result["materials"]["supplies"]:
        supplies.setdefault(s["id"], []).extend(s["reasons"])
    for r in result["materials"]["reservations"]:
        if r["ref"] in mine and r["reasons"]:
            # Report the underlying fault, not just that the source was refused.
            for x in r["reasons"]:
                causes = supplies.get(r["source"], []) if x["code"] == "SOURCE_NOT_USABLE" else [x]
                out += [dict(code=c["code"], message=f"{r['source']}: {c['message']}", refs=[r["ref"], *c["refs"]]) for c in causes]
    return out


def compare(po="PO-71", delay=14, hold=False, imported=None, root=DATA, stock=STOCK, recovery=RECOVERY, signed=None):
    options, digest = read_options(recovery)
    run = lambda option=None: simulate(po, delay, hold, root=root, imported=imported, materials=True, stock=stock, recovery=option, signed=signed)
    due = lambda result: {n["id"]: n for n in sorted(result["nodes"], key=lambda n: n["id"]) if n["due"]}
    waiting = run()
    wait = due(waiting)
    arrivals = {n["id"]: n["forecast"] for n in waiting["nodes"]}

    def describe(option, result, reasons):
        entry = dict(id=option["id"], name=option["name"], actions=option["costs"], currency=CURRENCY,
                     cost=neat(sum((c["cost"] for c in option["costs"]), Decimal(0))), feasible=not reasons, reasons=reasons,
                     deliveries=[], avoided=None, meets_all=False)
        if reasons:
            return entry
        for key, n in due(result).items():
            before = wait[key]["late"]
            entry["deliveries"].append(dict(
                id=key, name=n["name"], due=n["due"], forecast=n["forecast"], late=n["late"], status=n["status"], evidence=n["evidence"],
                avoided=before - n["late"] if before is not None and n["late"] is not None else None,
                newly_dated=wait[key]["forecast"] is None and n["forecast"] is not None))
        known = [d["avoided"] for d in entry["deliveries"] if d["avoided"] is not None]
        entry["avoided"] = sum(known) if known else None
        entry["meets_all"] = all(d["late"] == 0 for d in entry["deliveries"])
        return entry

    out = [describe(dict(id="WAIT", name="Wait", costs=[]), waiting, [])]
    for option in options:
        result = run(option)
        after = {n["id"]: n["forecast"] for n in result["nodes"]}
        for order, x in option["expedites"].items():
            known = arrivals.get(order) and after.get(order)
            x["gain"] = (arrivals[order] - after[order]).days if known else 0
        out.append(describe(option, result, problems(option, result)))
    winners = [o for o in out if o["meets_all"]]
    low = min((o["cost"] for o in winners), default=None)
    return dict(order=po, delay=delay, hold=hold, snapshot=waiting["snapshot"], witness=waiting.get("witness"), stock=waiting["materials"]["snapshot"], recovery=digest,
                cheapest=[o["id"] for o in winners if o["cost"] == low], options=out)


if __name__ == "__main__":
    print(json.dumps(compare(), default=str, indent=2, ensure_ascii=False))
