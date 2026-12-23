"""Earliest feasible finish dates for a synthetic, unlimited-capacity factory."""
import csv
import json
from datetime import date, timedelta
from graphlib import TopologicalSorter, CycleError
from pathlib import Path

import materials as stockroom

DATA = Path(__file__).parent / "data"
START = date(2027, 1, 4)


def rows(root, filename):
    with (root / filename).open(encoding="utf-8", newline="") as stream:
        for line, row in enumerate(csv.DictReader(stream), 2):
            yield row, f"{filename}#{line}"


def load(root=DATA, imported=None, supply=None, purchases=()):
    """Imported receipts replace every curated ETA. A missing one stays None."""
    nodes = {}
    receipts = {r["order"]: r for r in imported["accepted"]} if imported else {}
    for file in ("orders.csv", "tasks.csv"):
        for r, source in rows(root, file):
            key = r["id"].strip()
            if not key or key in nodes:
                raise ValueError(f"Invalid or duplicate ID at {source}")
            days = int(r.get("days", 0))
            if days < 0:
                raise ValueError(f"Negative duration at {source}")
            nodes[key] = dict(name=r["name"], days=days, source=source,
                              eta=date.fromisoformat(r["eta"]) if "eta" in r else None,
                              due=date.fromisoformat(r["due"]) if r.get("due") else None,
                              parents={}, inbound="eta" in r, receipt=None, demands=[],
                              raw={k: r[k] for k in ("eta", "days", "due") if r.get(k)})
            if imported and "eta" in r:
                receipt = receipts.get(key)
                nodes[key].update(receipt=receipt, eta=date.fromisoformat(receipt["eta"]) if receipt else None)
    for source, r in purchases:
        if r["id"] in nodes:
            raise ValueError(f"Invalid or duplicate ID at {source}")
        nodes[r["id"]] = dict(name=f"Purchase for {r['demand']}", days=0, source=source, eta=date.fromisoformat(r["eta"]), due=None,
                              parents={}, inbound=True, receipt=None, demands=[], raw={"eta": r["eta"]})
    for r, source in rows(root, "dependencies.csv"):
        a, b = r["before"], r["after"]
        if a not in nodes or b not in nodes or nodes[b]["inbound"] or a in nodes[b]["parents"]:
            raise ValueError(f"Invalid link at {source}")
        nodes[b]["parents"][a] = source
    if supply:
        apply_materials(nodes, supply)
    event = json.loads((root / "witness.json").read_text(encoding="utf-8"))
    if (event.get("fixture") is not True or event.get("decision") != "Reject"
            or event.get("blocks") not in nodes):
        raise ValueError("Invalid synthetic QA fixture")
    try:
        order = list(TopologicalSorter({k: n["parents"] for k,n in nodes.items()}).static_order())
    except CycleError as exc:
        raise ValueError(f"Cyclic route {exc.args[1]}") from exc
    return nodes, order, event


def apply_materials(nodes, supply):
    """Replace each order link with what was actually allocated to the task."""
    parts = {s["id"]: s["part"] for s in supply["supplies"] if s["kind"] == "order"}
    for d in supply["demands"]:
        if d["task"] not in nodes or nodes[d["task"]]["inbound"]:
            raise ValueError(f"Unknown operation at {d['ref']}")
        nodes[d["task"]]["demands"].append(d)
    for key, node in nodes.items():
        orders = [p for p in node["parents"] if nodes[p]["inbound"]]
        for p in orders:
            if parts.get(p) not in {d["part"] for d in node["demands"]}:
                raise ValueError(f"{key} depends on {p} but has no demand for its part")
            del node["parents"][p]
        for d in node["demands"]:
            for a in d["allocations"]:
                if a["kind"] != "lot":
                    if a["source"] not in nodes or not nodes[a["source"]]["inbound"]:
                        raise ValueError(f"Order line {a['source']} has no scheduled order")
                    node["parents"].setdefault(a["source"], d["ref"])


def arrival(key, node, po, delay, rush):
    """Delayed ETA, pulled in by an expedite but never past its earliest date."""
    day = node["eta"] + timedelta(days=delay if key == po else 0)
    if key in rush:
        day = min(day, max(rush[key]["earliest"], day - timedelta(days=rush[key]["days"])))
    return day


def evidence(key, nodes, holds, path, blockers, forecast, po, delay, imported, demands, rush):
    """List the source values behind one date, or what is stopping it."""
    item = lambda ref, column, raw, value, note: dict(ref=ref, column=column, raw=raw, value=value, note=note)
    out = []
    if forecast is None:
        for b in blockers:
            if b in holds:
                h = holds[b]
                out.append(item(h["ref"], h["column"], h["raw"], None, h["note"]))
            elif b in demands:
                d = demands[b]
                why = "; ".join(r["message"] for r in d["reasons"]) or f"{d['allocated']} {d['unit']} usable, {d['short']} {d['unit']} short"
                out.append(item(d["ref"], "qty", d["raw"], None, f"{d['task']} needs {d['part']} rev {d['revision'] or '(blank)'} in {d['unit'] or '(no unit)'}. {why}"))
            else:
                refs = imported["claims"].get(b, [])
                out.append(item(", ".join(refs) or None, None, None, None,
                                f"No accepted receipt for {b}. " + ("Review the quarantined rows" if refs else "No row mentions it")))
    else:
        for step in path:
            n = nodes[step]
            if n["inbound"]:
                r = n["receipt"]
                if r:
                    f = next(f for f in r["fields"] if f["field"] == "eta")
                    out.append(item(r["ref"], f["column"], f["raw"], f["value"], f"{step} arrival, {f['rule']}"))
                else:
                    out.append(item(n["source"], "eta", n["raw"]["eta"], n["eta"], f"{step} arrival"))
                if step == po and delay:
                    out.append(item("scenario", "delay", str(delay), None, f"Simulated delay on {po}, calendar days"))
                day = arrival(step, n, po, delay, rush)
                if step in rush:
                    x = rush[step]
                    out.append(item(x["ref"], "days_saved", str(x["days"]), day, f"{step} expedited by up to {x['days']} days, not before {x['earliest']}"))
                early = day < START
            else:
                early = not n["parents"]
            if early:
                out.append(item("engine.py", "START", START.isoformat(), START, "Work cannot begin before the planning start"))
            for d in n["demands"]:
                for a in d["allocations"]:
                    out.append(item(d["ref"], "qty", d["raw"], None, f"{step} takes {a['qty']} {d['unit']} of {d['part']} from {a['source']}"
                                    + (f", reserved at {a['reservation']}" if a["reservation"] else "")))
            if n["days"]:
                out.append(item(n["source"], "days", n["raw"]["days"], n["days"], f"{n['name']} duration, calendar days"))
    if nodes[key]["due"]:
        out.append(item(nodes[key]["source"], "due", nodes[key]["raw"]["due"], nodes[key]["due"], "Promise date, compared with the forecast"))
    return out


def find_holds(nodes, demands, event, hold, signed):
    """Every active hold by ID. An unusable one stops the run instead of being dropped."""
    if not signed:
        return {event["event"]: dict(blocks=event["blocks"], ref="witness.json", column="blocks", raw=event["blocks"],
                                     note=f"Simulated QA hold {event['event']}: {event['reason']}")} if hold else {}
    for w in signed["welds"]:
        if w["operation"] not in nodes or nodes[w["operation"]]["inbound"]:
            raise ValueError(f"Unknown operation at {w['ref']}")
    holds = {h["id"]: h for h in signed["holds"]}
    if len(holds) != len(signed["holds"]) or set(holds) & (set(nodes) | set(demands)):
        raise ValueError("A signed hold reuses an existing ID")
    return holds


def simulate(po="PO-71", delay=14, hold=False, root=DATA, imported=None, materials=False, stock=stockroom.STOCK, recovery=None, signed=None):
    """Run one scenario. `signed` is a witness.assess() result and replaces the simulated hold."""
    receipts = {r["order"]: r for r in imported["accepted"]} if imported else {}
    recovery = recovery or {}
    purchases, rush = recovery.get("purchases", ()), recovery.get("expedites", {})
    if purchases and not materials:
        raise ValueError("A purchase only makes sense with the material check on")
    supply = stockroom.plan(stock, receipts, purchases, recovery.get("claims", ())) if materials else None
    demands = {d["id"]: d for d in supply["demands"]} if supply else {}
    nodes, order, event = load(root, imported, supply, purchases)
    if po not in nodes or not nodes[po]["inbound"] or type(delay) is not int or not 0 <= delay <= 60 or type(hold) is not bool:
        raise ValueError("Choose a known purchase order, 0–60 days and a boolean hold")

    if signed and hold:
        raise ValueError("Use either the simulated hold or signed events")
    holds = find_holds(nodes, demands, event, hold, signed)

    def walk(extra, holds, rush):
        finish, paths, blockers = {}, {}, {}
        for key in order:
            node = nodes[key]
            parents = list(node["parents"])
            missing = [p for p in parents if finish[p] is None]
            blockers[key] = list(dict.fromkeys(b for p in parents for b in blockers[p]))
            short = [d["id"] for d in node["demands"] if not d["filled"]]
            blockers[key] += short
            held = [h for h, x in holds.items() if x["blocks"] == key]
            if held:
                finish[key], paths[key] = None, [held[0], key]
                blockers[key][:0] = held
                continue
            if node["inbound"] and not node["eta"]:
                finish[key], paths[key], blockers[key] = None, [key], [key]
                continue
            if short:
                finish[key], paths[key] = None, [short[0], key]
                continue
            if missing:
                finish[key], paths[key] = None, paths[missing[0]] + [key]
                continue
            driver = max(parents, key=finish.get, default=None)
            ready = finish[driver] if driver else START
            if node["eta"]:
                ready = max(START, arrival(key, node, po, extra, rush))
            finish[key] = ready + timedelta(days=node["days"])
            paths[key] = (paths[driver] if driver else []) + [key]
        return finish, paths, blockers

    base, _, _ = walk(0, {}, {})
    forecast, paths, blockers = walk(delay, holds, rush)
    results = []
    for key in order:
        n, day = nodes[key], forecast[key]
        slip = (day-base[key]).days if day else None
        late = max(0, (day-n["due"]).days) if day and n["due"] else None
        status = ("Held" if set(blockers[key]) & set(holds) else "Short" if set(blockers[key]) & set(demands) else "Unknown") if not day else "Late" if late else "Shifted" if slip else "Stable"
        why = evidence(key, nodes, holds, paths[key], blockers[key], day, po, delay, imported, demands, rush)
        public = {k: v for k, v in n.items() if k not in ("inbound", "receipt", "raw", "demands")}
        results.append(dict(id=key, **public, inbound=n["inbound"], blockers=blockers[key], evidence=why, baseline=base[key], forecast=day,
                            slip=slip, late=late, status=status, path=paths[key]))
    out = dict(order=po, delay=delay, hold=hold, event=None if signed else event, nodes=results,
               snapshot=imported["snapshot"] if imported else None)
    if supply:
        out["materials"] = supply
    if signed:
        out["witness"] = {k: signed[k] for k in ("through", "total", "snapshot", "welds")}
    return out


if __name__ == "__main__":
    print(json.dumps(simulate(), default=str, indent=2))
