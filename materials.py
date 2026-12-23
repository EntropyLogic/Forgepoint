"""Allocate fictional stock and inbound orders to operations.

Quantities are decimals with an explicit unit. Nothing is converted, no unit is
allocated twice, and anything unclear is left out with a reason.
"""
import csv
import hashlib
import io
import re
from decimal import Decimal
from pathlib import Path

STOCK = Path(__file__).parent / "stock"
COLUMNS = {
    "parts.csv": ["part", "name", "unit", "revision"],
    "order_lines.csv": ["order", "part", "revision", "qty", "unit"],
    "lots.csv": ["lot", "part", "revision", "qty", "unit", "status"],
    "demands.csv": ["id", "task", "part", "revision", "qty", "unit", "priority"],
    "reservations.csv": ["id", "demand", "source", "qty", "unit"],
}


class ConfigError(ValueError):
    """A trusted setup file is wrong. The whole calculation stops."""


def neat(value):
    return value.quantize(Decimal(1)) if value == value.to_integral_value() else value.normalize()


def quantity(text):
    """Return a positive decimal, or None. Never strip separators or units."""
    if not re.fullmatch(r"\d{1,7}(\.\d{1,3})?", text.strip(), re.ASCII):
        return None
    return neat(Decimal(text.strip())) or None


def read_tables(root, layout):
    """Read every file once so the digest covers exactly what was used."""
    tables, digests = {}, {}
    for name, columns in layout.items():
        try:
            raw = (root / name).read_bytes()
            reader = csv.reader(io.StringIO(raw.decode("utf-8-sig"), newline=""), strict=True)
            lines = [(reader.line_num, cells) for cells in reader if cells]
        except (OSError, UnicodeDecodeError, csv.Error) as exc:
            raise ConfigError(f"{name}: cannot be read ({type(exc).__name__})") from None
        if not lines or lines[0][1] != columns:
            raise ConfigError(f"{name}: expected columns {', '.join(columns)}")
        for line, cells in lines[1:]:
            if len(cells) != len(columns):
                raise ConfigError(f"{name}#{line}: wrong number of columns")
        tables[name] = [(f"{name}#{line}", dict(zip(columns, cells))) for line, cells in lines[1:]]
        digests[name] = hashlib.sha256(raw).hexdigest()
    return tables, digests


def combined(digests):
    return hashlib.sha256("".join(f"{k}:{v}\n" for k, v in sorted(digests.items())).encode()).hexdigest()[:16]


def read_stock(root=STOCK):
    return read_tables(root, COLUMNS)


def read_parts(tables):
    parts = {}
    for ref, row in tables["parts.csv"]:
        if not all(v.strip() for v in row.values()) or row["part"] in parts:
            raise ConfigError(f"{ref}: blank or duplicate part")
        parts[row["part"]] = row
    return parts


def reason(code, message, refs=()):
    return dict(code=code, message=message, refs=list(refs))


def check(row, parts):
    """Reasons this quantity cannot be used for its part."""
    part = parts.get(row["part"])
    if not part:
        return [reason("UNKNOWN_PART", f"{row['part'] or 'Blank part'} is not in the part list")]
    out = []
    if not row["revision"].strip():
        out.append(reason("UNKNOWN_REVISION", "No revision is recorded, so it needs review before use"))
    elif row["revision"] != part["revision"]:
        out.append(reason("REVISION_MISMATCH", f"Revision {row['revision']} does not match required revision {part['revision']}"))
    if row["unit"] != part["unit"]:
        out.append(reason("UNIT_MISMATCH", f"Counted in {row['unit'] or 'no unit'}, but {row['part']} is tracked in {part['unit']}. No conversion is assumed"))
    if quantity(row["qty"]) is None:
        out.append(reason("BAD_QUANTITY", f"{row['qty'] or 'Blank'} is not a positive quantity"))
    return out


def plan(root=STOCK, receipts=None, purchases=(), claims=()):
    """Allocate once, independent of dates. Receipts replace ordered quantities.

    Reservations go first. Remaining demands follow their unique priority, using
    lots and then orders in file order. Purchases and claims are the extra
    supplies and reservations of one recovery option, checked by the same rules.
    """
    tables, digests = read_stock(root)
    parts = read_parts(tables)
    receipts = receipts or {}

    supplies = []
    for table, key, kind in ((tables["lots.csv"], "lot", "lot"), (tables["order_lines.csv"], "order", "order"), (purchases, "id", "purchase")):
        for ref, row in table:
            s = dict(id=row[key], kind=kind, ref=ref, part=row["part"], revision=row["revision"], unit=row["unit"],
                     raw=row["qty"], qty=quantity(row["qty"]), reasons=check(row, parts), withheld=False)
            if kind == "lot" and row["status"] != "Available":
                s["reasons"].append(reason("NOT_AVAILABLE", f"Status is {row['status'] or 'blank'}"))
            if kind == "order" and row["order"] in receipts:
                r = receipts[row["order"]]
                s.update(ref=r["ref"], raw=next(f["raw"] for f in r["fields"] if f["field"] == "quantity"), qty=quantity(r["quantity"]))
            supplies.append(s)
    by_id = {}
    for s in supplies:
        by_id.setdefault(s["id"], []).append(s)
    for key, group in by_id.items():
        if len(group) > 1 or not key.strip():
            for s in group:
                s["reasons"].append(reason("DUPLICATE_ID", f"{key or 'Blank ID'} is not unique. None of these rows is used",
                                           [o["ref"] for o in group if o is not s]))
    left = {s["id"]: s["qty"] for s in supplies if not s["reasons"]}
    source = {s["id"]: s for s in supplies if not s["reasons"]}

    demands = {}
    priorities = set()
    for ref, row in tables["demands.csv"]:
        if not row["id"].strip() or row["id"] in demands or not re.fullmatch(r"[1-9]\d{0,5}", row["priority"], re.ASCII) or int(row["priority"]) in priorities:
            raise ConfigError(f"{ref}: demand IDs and whole-number priorities must be unique")
        priorities.add(int(row["priority"]))
        demands[row["id"]] = dict(id=row["id"], ref=ref, task=row["task"], part=row["part"], revision=row["revision"], unit=row["unit"],
                                  raw=row["qty"], qty=quantity(row["qty"]), priority=int(row["priority"]), reasons=check(row, parts), allocations=[])

    reservations = []
    for ref, row in [*tables["reservations.csv"], *claims]:
        r = dict(id=row["id"], ref=ref, demand=row["demand"], source=row["source"], unit=row["unit"], raw=row["qty"], qty=quantity(row["qty"]), reasons=[])
        reservations.append(r)
        fail = lambda *a: r["reasons"].append(reason(*a))
        d, group = demands.get(r["demand"]), by_id.get(r["source"])
        if not d:
            fail("UNKNOWN_DEMAND", f"No demand is called {r['demand'] or '(blank)'}")
        elif d["reasons"]:
            fail("DEMAND_REJECTED", f"{d['id']} cannot be filled as written", [d["ref"]])
        if not group:
            fail("UNKNOWN_SOURCE", f"No lot or order is called {r['source'] or '(blank)'}")
        elif r["source"] not in source:
            fail("SOURCE_NOT_USABLE", f"{r['source']} cannot be used", [s["ref"] for s in group])
        if r["qty"] is None:
            fail("BAD_QUANTITY", f"{r['raw'] or 'Blank'} is not a positive quantity")
        if d and r["source"] in source:
            s = source[r["source"]]
            if s["part"] != d["part"]:
                fail("PART_MISMATCH", f"{s['id']} holds {s['part']}, but {d['id']} needs {d['part']}")
            elif r["unit"] != s["unit"]:
                fail("UNIT_MISMATCH", f"Reserved in {r['unit'] or 'no unit'}, but {s['id']} is tracked in {s['unit']}")
    for field, code, limit, label in (("id", "DUPLICATE_ID", None, None),
                                      ("source", "OVER_RESERVED", left, "has"),
                                      ("demand", "OVER_DEMAND", {k: d["qty"] for k, d in demands.items()}, "needs")):
        groups = {}
        for r in reservations:
            if limit is None or not r["reasons"]:
                groups.setdefault(r[field], []).append(r)
        for key, group in groups.items():
            if limit is None:
                bad, text = len(group) > 1 or not key.strip(), f"Reservation {key or '(blank)'} is not unique"
            else:
                total = neat(sum(r["qty"] for r in group))
                bad, text = total > limit[key], f"Reservations total {total}, but {key} {label} {limit[key]}. None is chosen automatically"
            if bad:
                for r in group:
                    r["reasons"].append(reason(code, text, [o["ref"] for o in group if o is not r]))

    def take(demand, supply, amount, ref):
        left[supply] = neat(left[supply] - amount)
        demand["allocations"].append(dict(source=supply, kind=source[supply]["kind"], qty=amount, ref=source[supply]["ref"], reservation=ref))

    for r in reservations:
        if not r["reasons"]:
            take(demands[r["demand"]], r["source"], r["qty"], r["ref"])
        elif r["source"] in source:
            # Someone claims this supply but the claim is unclear. Do not give it to anyone else.
            source[r["source"]]["withheld"] = True
    ordered = sorted(demands.values(), key=lambda d: d["priority"])
    for d in ordered:
        need = Decimal(0) if d["reasons"] else d["qty"] - sum(a["qty"] for a in d["allocations"])
        for key, s in source.items():
            amount = min(need, left[key])
            if s["part"] == d["part"] and not s["withheld"] and amount > 0:
                take(d, key, neat(amount), None)
                need -= amount
        d["allocated"] = neat(sum((a["qty"] for a in d["allocations"]), Decimal(0)))
        d["short"] = None if d["qty"] is None else neat(d["qty"] - d["allocated"])
        d["filled"] = not d["reasons"] and d["short"] == 0
    for s in supplies:
        s["left"] = left.get(s["id"]) if not s["reasons"] else None
    return dict(snapshot=combined(digests), supplies=supplies, demands=ordered, reservations=reservations)
