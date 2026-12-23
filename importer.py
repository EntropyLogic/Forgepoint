"""Read-only import of messy synthetic supplier CSVs.

Every row ends up accepted or quarantined with reasons. Nothing is written, no
value is guessed, and identical input bytes always give an identical result.
"""
import csv
import hashlib
import io
import json
import re
import sys
import unicodedata
from datetime import date
from pathlib import Path

from engine import DATA, simulate
from materials import STOCK, ConfigError, quantity, read_parts, read_stock

INBOUND = Path(__file__).parent / "inbound"
VERSION = "m2.1"
MAX_BYTES, MAX_ROWS, MAX_CELL = 64 * 1024, 500, 500
FIELDS = ("record", "supplier", "order", "eta", "quantity")
FORMATS = {
    "YYYY-MM-DD": r"(?P<y>\d{4})-(?P<m>\d{2})-(?P<d>\d{2})",
    "MM/DD/YYYY": r"(?P<m>\d{2})/(?P<d>\d{2})/(?P<y>\d{4})",
    "DD/MM/YYYY": r"(?P<d>\d{2})/(?P<m>\d{2})/(?P<y>\d{4})",
}


class FileRejected(ValueError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def canonical_json(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def sha(raw):
    return hashlib.sha256(raw).hexdigest()


def match_key(text):
    """Ignore case, spacing and punctuation only. Anything else needs an alias."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).casefold() if c.isalnum())


def read_bytes(path):
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise FileRejected("FILE_TOO_LARGE", f"File exceeds {MAX_BYTES} bytes")
    return raw


def parse_csv(raw):
    """Return header and (physical line number, cells) for each non-blank row."""
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise FileRejected("BAD_ENCODING", "File is not valid UTF-8") from None
    reader, out, line = csv.reader(io.StringIO(text, newline=""), strict=True), [], 1
    try:
        for cells in reader:
            if cells:
                out.append((line, cells))
            line = reader.line_num + 1
    except csv.Error as exc:
        raise FileRejected("BAD_CSV", f"Malformed CSV near line {reader.line_num}: {exc}") from None
    if not out:
        raise FileRejected("EMPTY_FILE", "File has no header")
    if len(out) - 1 > MAX_ROWS:
        raise FileRejected("TOO_MANY_ROWS", f"File exceeds {MAX_ROWS} rows")
    return [h.strip() for h in out[0][1]], out[1:]


def config_rows(name, raw, columns):
    try:
        header, rows = parse_csv(raw)
    except FileRejected as exc:
        raise ConfigError(f"{name}: {exc}") from None
    if header != columns:
        raise ConfigError(f"{name}: expected columns {', '.join(columns)}")
    for line, cells in rows:
        if len(cells) != len(columns) or not all(c.strip() for c in cells):
            raise ConfigError(f"{name}#{line}: every column needs a value")
        yield f"{name}#{line}", [c.strip() for c in cells]


class Mappings:
    """Explicit lookup tables. Two targets for one key is ambiguous, never a ranking."""

    def __init__(self, files, orders_raw):
        self.index = {"supplier": {}, "order": {}}
        known = {"supplier": set(), "order": set()}
        for ref, (key, name) in config_rows("suppliers.csv", files["suppliers.csv"], ["id", "name"]):
            if key in known["supplier"]:
                raise ConfigError(f"{ref}: duplicate supplier {key}")
            known["supplier"].add(key)
            self.add("supplier", key, key, ref)
            self.add("supplier", name, key, ref)
        for ref, (key, _, _) in config_rows("orders.csv", orders_raw, ["id", "name", "eta"]):
            known["order"].add(key)
            self.add("order", key, key, ref)
        self.owner = {}
        for ref, (order, supplier) in config_rows("order_links.csv", files["order_links.csv"], ["order", "supplier"]):
            if order not in known["order"] or supplier not in known["supplier"] or order in self.owner:
                raise ConfigError(f"{ref}: unknown or repeated link {order} / {supplier}")
            self.owner[order] = (supplier, ref)
        for ref, (kind, alias, target) in config_rows("aliases.csv", files["aliases.csv"], ["kind", "alias", "canonical"]):
            if kind not in known or target not in known[kind] or not match_key(alias):
                raise ConfigError(f"{ref}: alias must map to a known supplier or order")
            self.add(kind, alias, target, ref)

    def add(self, kind, text, target, ref):
        refs = self.index[kind].setdefault(match_key(text), {}).setdefault(target, [])
        if ref not in refs:
            refs.append(ref)

    def find(self, kind, text):
        return self.index[kind].get(match_key(text), {})


def load_manifest(raw):
    try:
        m = json.loads(raw)
        if m["fixture"] is not True:
            raise ConfigError("manifest.json: only synthetic fixtures may be imported")
        window = date.fromisoformat(m["eta_from"]), date.fromisoformat(m["eta_to"])
        str(m["batch"]), str(m["mapping_version"])
        names = [f["file"] for f in m["files"]]
        if len(set(names)) != len(names):
            raise ConfigError("manifest.json: a file is listed twice")
        for f in m["files"]:
            headers = [f["columns"][k] for k in FIELDS] + f["preserve"]
            if (not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*\.csv", f["file"]) or f["date_format"] not in FORMATS
                    or not isinstance(f["unit"], str) or not f["unit"].strip() or set(f["columns"]) != set(FIELDS) or len(set(headers)) != len(headers)):
                raise ConfigError(f"manifest.json: invalid entry for {f['file']}")
    except (KeyError, TypeError, AttributeError, json.JSONDecodeError, UnicodeDecodeError) as exc:
        raise ConfigError(f"manifest.json: missing or malformed ({type(exc).__name__})") from None
    except ConfigError:
        raise
    except ValueError as exc:
        raise ConfigError(f"manifest.json: {exc}") from None
    return m, window


def reason(code, message, column=None, raw=None, refs=()):
    return dict(code=code, message=message, column=column, raw=raw, refs=list(refs))


def read_row(spec, header, line, cells, maps, window, lines):
    """Resolve one row independently. Cross-row checks run later."""
    row = dict(ref=f"{spec['file']}#{line}", file=spec["file"], line=line, record_id=None,
               supplier=None, order=None, eta=None, quantity=None, unit=spec["unit"], order_candidates=[], fields=[], reasons=[],
               raw=[dict(column=header[i] if i < len(header) else f"(extra cell {i + 1})", value=v)
                    for i, v in enumerate(cells)])
    fail = lambda *a, **k: row["reasons"].append(reason(*a, **k))
    if len(cells) != len(header):
        fail("ROW_SHAPE", f"Row has {len(cells)} cells but the header has {len(header)}, so values cannot be matched to columns")
        return row
    raw = dict(zip(header, cells))
    for column, value in raw.items():
        if len(value) > MAX_CELL:
            fail("CELL_TOO_LONG", f"Value exceeds {MAX_CELL} characters", column)
    if row["reasons"]:
        return row

    def keep(field, value, rule, refs=()):
        column = spec["columns"][field]
        row[field] = value
        row["fields"].append(dict(field=field, column=column, raw=raw[column], value=value, rule=rule, refs=list(refs)))

    for field in FIELDS:
        column = spec["columns"][field]
        text = raw[column].strip()
        if not text or (field in ("record", "supplier", "order") and not match_key(text)):
            fail("MISSING_VALUE", f"{column} is blank or has no usable characters", column, raw[column])
        elif field in ("supplier", "order"):
            found = maps.find(field, text)
            if field == "order":
                row["order_candidates"] = sorted(found)
            if not found:
                code = "MISSING_LINK" if field == "order" else "UNKNOWN_SUPPLIER"
                fail(code, f"No known {field} or alias matches this value", column, raw[column])
            elif len(found) > 1:
                options = " or ".join(sorted(found))
                fail("AMBIGUOUS_ALIAS", f"Alias could mean {options}. Correct the alias table before importing",
                     column, raw[column], [r for k in sorted(found) for r in found[k]])
            else:
                (value, refs), = found.items()
                alias = all(r.startswith("aliases.csv") for r in refs)
                keep(field, value, "alias table" if alias else "exact" if raw[column] == value else "formatting only", refs)
        elif field == "eta":
            fmt = spec["date_format"]
            hit = re.fullmatch(FORMATS[fmt], text, re.ASCII)
            try:
                value = date(*(int(hit[k]) for k in "ymd")) if hit else None
            except ValueError:
                value = None
            if not value:
                fail("BAD_DATE", f"Not a real calendar date in this file's declared {fmt} format", column, raw[column])
            elif not window[0] <= value <= window[1]:
                fail("DATE_OUT_OF_RANGE", f"{value} is outside the accepted window {window[0]} to {window[1]}", column, raw[column])
            else:
                keep(field, value.isoformat(), f"read as {fmt}", ["manifest.json"])
        elif field == "quantity":
            if quantity(text) is None:
                fail("BAD_QUANTITY", "Not a positive number with up to three decimals", column, raw[column])
            else:
                keep(field, str(quantity(text)), f"counted in {spec['unit']}", ["manifest.json"])
        else:
            keep(field, match_key(text).upper(), "record key")
    key = row.pop("record", None)
    if row["supplier"] and key:
        row["record_id"] = f"{row['supplier']}:{key}"
    if row["supplier"] and row["order"]:
        owner, ref = maps.owner.get(row["order"], (None, None))
        if owner != row["supplier"]:
            fail("LINK_MISMATCH", f"{row['order']} is linked to {owner or 'no supplier'}, not {row['supplier']}",
                 spec["columns"]["order"], raw[spec["columns"]["order"]], [ref] if ref else [])
    if row["order"] and not any(r["code"] == "LINK_MISMATCH" for r in row["reasons"]):
        ref, line_item = lines.get(row["order"], (None, None))
        column = spec["columns"]["quantity"]
        if not line_item:
            fail("MISSING_LINK", f"{row['order']} has no single order line to check the quantity against", column, raw[column])
        elif line_item["unit"] != spec["unit"]:
            fail("UNIT_MISMATCH", f"This file counts in {spec['unit']}, but {row['order']} was ordered in {line_item['unit']}. No conversion is assumed",
                 column, raw[column], [ref])
        elif row["quantity"] and quantity(line_item["qty"]) and quantity(row["quantity"]) > quantity(line_item["qty"]):
            fail("OVER_ORDERED", f"More than the {line_item['qty']} {line_item['unit']} ordered on {row['order']}", column, raw[column], [ref])
    # What this row claims, for deciding whether a repeated ID agrees with itself.
    row["claim"] = {spec["columns"][f]: row[f] or raw[spec["columns"][f]].strip() for f in ("order", "eta", "quantity")}
    row["claim"].update((c, raw[c].strip()) for c in spec["preserve"])
    return row


def cross_check(rows):
    groups = {}
    for row in rows:
        if row["record_id"]:
            groups.setdefault(row["record_id"], []).append(row)
    for record_id, group in groups.items():
        if len(group) == 1:
            continue
        if all(r["claim"] == group[0]["claim"] for r in group):
            for r in group[1:]:
                r["reasons"].append(reason("DUPLICATE_ID", f"{record_id} already appears with the same values. This repeat is ignored",
                                           refs=[group[0]["ref"]]))
        else:
            show = lambda r: ", ".join(f"{c} = {v or '(blank)'}" for c, v in r["claim"].items()
                                       if any(o["claim"].get(c) != v for o in group))
            for r in group:
                other = "; ".join(f"{o['ref']} has {show(o)}" for o in group if o is not r)
                r["reasons"].append(reason("CONFLICTING_DUPLICATE", f"{record_id} appears more than once. This row has {show(r)}, but {other}. "
                                           "No row is chosen automatically",
                                           refs=[o["ref"] for o in group if o is not r]))
    receipts = {}
    for row in rows:
        if not row["reasons"]:
            receipts.setdefault(row["order"], []).append(row)
    for order, group in receipts.items():
        if len(group) > 1:
            for r in group:
                r["reasons"].append(reason("MULTIPLE_RECEIPTS", f"{order} has {len(group)} separate receipts. Split deliveries are not modeled yet",
                                           refs=[o["ref"] for o in group if o is not r]))


def run_import(root=INBOUND, data=DATA, stock=STOCK):
    config = {}
    for name in ("manifest.json", "suppliers.csv", "aliases.csv", "order_links.csv"):
        try:
            config[name] = read_bytes(root / name)
        except (OSError, FileRejected) as exc:
            raise ConfigError(f"{name}: {exc}") from None
    reference = {p.name: p.read_bytes() for p in sorted(data.iterdir()) if p.suffix in (".csv", ".json")}
    manifest, window = load_manifest(config["manifest.json"])
    maps = Mappings(config, reference["orders.csv"])
    tables, stock_digests = read_stock(stock)
    read_parts(tables)
    lines = {}
    for ref, row in tables["order_lines.csv"]:
        lines[row["order"]] = (None, None) if row["order"] in lines else (ref, row)

    files, rows, seen = [], [], {}
    for spec in manifest["files"]:
        entry = dict(file=spec["file"], sha256=None, status="read", rows=0, accepted=0, quarantined=0,
                     date_format=spec["date_format"], unit=spec["unit"], preserved=spec["preserve"], reason=None)
        files.append(entry)
        try:
            try:
                raw = read_bytes(root / "raw" / spec["file"])
            except OSError:
                raise FileRejected("FILE_UNREADABLE", "File is listed in the manifest but cannot be read") from None
            entry["sha256"] = sha(raw)
            if entry["sha256"] in seen:
                entry.update(status="replay", reason=reason(
                    "REPLAYED_FILE", f"Byte-for-byte copy of {seen[entry['sha256']]}. Its rows are not counted again"))
                continue
            header, body = parse_csv(raw)
            expected = list(spec["columns"].values()) + spec["preserve"]
            if sorted(header) != sorted(expected):
                missing, extra = [c for c in expected if c not in header], [c for c in header if c not in expected]
                raise FileRejected("BAD_COLUMNS", "Columns differ from the manifest. "
                                   f"Missing: {', '.join(missing) or 'none'}. Unexpected or repeated: {', '.join(extra) or 'repeated name'}")
            seen[entry["sha256"]] = spec["file"]
            entry["rows"] = len(body)
            rows += [read_row(spec, header, line, cells, maps, window, lines) for line, cells in body]
        except FileRejected as exc:
            entry.update(status="rejected", reason=reason(exc.code, str(exc)))
    cross_check(rows)
    for row in rows:
        row.pop("claim", None)
        bucket = "quarantined" if row["reasons"] else "accepted"
        next(f for f in files if f["file"] == row["file"])[bucket] += 1
    accepted = [r for r in rows if not r["reasons"]]
    quarantined = [r for r in rows if r["reasons"]]
    # Rejected rows that may still concern an order. Agreeing repeats carry no new information.
    claims = {}
    for r in quarantined:
        if {x["code"] for x in r["reasons"]} != {"DUPLICATE_ID"}:
            for order in r["order_candidates"]:
                claims.setdefault(order, []).append(r["ref"])

    inputs = dict(importer=VERSION, config={k: sha(v) for k, v in config.items()},
                  reference={k: sha(v) for k, v in reference.items()},
                  stock=stock_digests, files=[[f["file"], f["sha256"]] for f in files])
    result = dict(batch=manifest["batch"], mapping_version=manifest["mapping_version"], importer=VERSION,
                  snapshot=sha(canonical_json(inputs).encode())[:16], inputs=inputs,
                  counts=dict(rows=len(rows), accepted=len(accepted), quarantined=len(quarantined),
                              files_rejected=sum(f["status"] == "rejected" for f in files),
                              files_replayed=sum(f["status"] == "replay" for f in files)),
                  files=files, accepted=accepted, quarantined=quarantined, claims=claims)
    result["digest"] = sha(canonical_json(result).encode())
    return result


def preview(root=INBOUND, data=DATA, stock=STOCK):
    """Import result plus its effect on commitments. The engine does all date math."""
    result = run_import(root, data, stock)
    plan = {n["id"]: n for n in simulate(delay=0, root=data)["nodes"]}
    imported = simulate(delay=0, root=data, imported=result)["nodes"]
    impact = [dict(id=n["id"], name=n["name"], due=n["due"], curated=plan[n["id"]]["forecast"],
                   imported=n["forecast"], late=n["late"], status=n["status"], evidence=n["evidence"])
              for n in imported if n["due"]]
    return dict(result, impact=sorted(impact, key=lambda n: n["id"]))


def main(argv):
    if argv not in ([], ["--verify"]):
        print("Usage: python3 importer.py [--verify]", file=sys.stderr)
        return 2
    result = preview()
    if not argv:
        print(json.dumps(result, default=str, indent=2, ensure_ascii=False))
        return 0
    expected = json.loads((INBOUND / "replay.json").read_text(encoding="utf-8"))
    actual = {k: result[k] for k in ("snapshot", "digest")}
    print(f"expected {expected}\nactual   {actual}\n{'REPLAY MATCHES' if actual == expected else 'REPLAY DIFFERS'}")
    return int(actual != expected)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
