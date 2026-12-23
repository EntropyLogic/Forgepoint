"""Decide which operations are on QA hold from signed synthetic Witness events.

A release counts only when every check passes. Anything doubtful that a trusted
key really signed keeps the hold. Text nobody trusted signed changes nothing.
"""
import base64
import binascii
import csv
import hashlib
import io
import json
import re
from datetime import datetime
from pathlib import Path

from materials import ConfigError

try:
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    AVAILABLE = True
except ImportError:
    AVAILABLE = False

WITNESS = Path(__file__).parent / "witness"
CONTEXT = b"forgepoint-witness-v1\n"  # Signed with the payload, so a signature made for something else cannot fit.
MAX_BYTES, MAX_EVENTS = 16 * 1024, 200
DECISIONS = ("Reject", "Release")
FIELDS = {"fixture": bool, "event": str, "signer": str, "seq": int, "prev": (str, type(None)), "decision": str, "package": str,
          "revision": str, "weld": str, "decided_at": str, "reason": str, "releases": (str, type(None))}


class Unavailable(ValueError):
    """The optional signing package is missing, so nothing can be verified."""


def digest(payload):
    return hashlib.sha256(payload).hexdigest()


def strict_json(raw):
    def unique(pairs):
        out = dict(pairs)
        if len(out) != len(pairs):
            raise ValueError("repeated field")
        return out

    def refuse(_):
        raise ValueError("not a number")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=refuse)


def moment(text):
    if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", text, re.ASCII):
        raise ValueError("time must be UTC, YYYY-MM-DDTHH:MM:SSZ")
    return datetime.fromisoformat(text[:-1] + "+00:00")


def read_trust(raw):
    """The roster is the only source of keys. An event can never introduce one."""
    try:
        data = strict_json(raw)
        if data["fixture"] is not True:
            raise ConfigError("trust.json: only synthetic keys may be used")
        keys = {}
        for k in data["keys"]:
            if set(k) != {"key_id", "name", "may", "public_key", "valid_from", "valid_to", "revoked"} or type(k["revoked"]) is not bool:
                raise ConfigError("trust.json: every key needs the same fields")
            if k["key_id"] in keys or not set(k["may"]) <= set(DECISIONS) or len(bytes.fromhex(k["public_key"])) != 32:
                raise ConfigError(f"trust.json: invalid or repeated key {k['key_id']}")
            keys[k["key_id"]] = {**k, "from": moment(k["valid_from"]), "to": moment(k["valid_to"])}
    except ConfigError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, RecursionError) as exc:
        raise ConfigError(f"trust.json: missing or malformed ({type(exc).__name__})") from None
    if len({k["public_key"].lower() for k in keys.values()}) != len(keys):
        raise ConfigError("trust.json: one public key is listed twice")
    return keys


def read_packages(raw):
    try:
        rows = [(i, r) for i, r in enumerate(csv.reader(io.StringIO(raw.decode("utf-8"), newline=""), strict=True), 1) if r]
    except (UnicodeDecodeError, csv.Error) as exc:
        raise ConfigError(f"packages.csv: cannot be read ({type(exc).__name__})") from None
    if not rows or rows[0][1] != ["package", "revision", "weld", "operation"]:
        raise ConfigError("packages.csv: expected columns package, revision, weld, operation")
    out = {}
    for line, r in rows[1:]:
        if len(r) != 4 or not all(c.strip() for c in r) or (r[0], r[2]) in out:
            raise ConfigError(f"packages.csv#{line}: blank or repeated weld")
        out[r[0], r[2]] = dict(package=r[0], revision=r[1], weld=r[2], operation=r[3], ref=f"packages.csv#{line}")
    return out


def reason(code, message, refs=()):
    return dict(code=code, message=message, refs=list(refs))


def open_envelope(raw, trust):
    """Return (payload bytes, key ID, problem). Payload is only returned once a trusted key has signed it."""
    try:
        if len(raw) > MAX_BYTES:
            raise ValueError("too large")
        e = strict_json(raw)
        if not isinstance(e, dict) or set(e) != {"payload", "key_id", "signature"} or not all(isinstance(v, str) for v in e.values()):
            raise ValueError("wrong fields")
        payload, signature = (base64.b64decode(e[k], validate=True) for k in ("payload", "signature"))
    except (ValueError, binascii.Error, RecursionError):
        return None, None, reason("MALFORMED", "This is not a valid signed event")
    key = trust.get(e["key_id"])
    if not key:
        return None, e["key_id"], reason("UNKNOWN_KEY", "The signing key is not in the trust roster")
    try:
        Ed25519PublicKey.from_public_bytes(bytes.fromhex(key["public_key"])).verify(signature, CONTEXT + payload)
    except InvalidSignature:
        return None, e["key_id"], reason("BAD_SIGNATURE", f"The signature does not match key {e['key_id']}")
    return payload, e["key_id"], None


def read_payload(payload):
    """Return (event or None, whatever could be parsed)."""
    try:
        p = strict_json(payload)
    except (ValueError, RecursionError):
        return None, {}
    if not isinstance(p, dict):
        return None, {}
    try:
        if set(p) != set(FIELDS) or not all(isinstance(p[k], t) for k, t in FIELDS.items()) or type(p["seq"]) is not int:
            raise ValueError("wrong fields")
        moment(p["decided_at"])
        if not all(v.isprintable() and len(v) <= 200 for v in p.values() if isinstance(v, str)):
            raise ValueError("unprintable or long text")
        # REVIEW- is reserved, so no event can take the ID of a hold made here.
        if not re.fullmatch(r"(?!REVIEW-)[A-Z0-9-]{1,40}", p["event"], re.ASCII):
            raise ValueError("bad event ID")
        if (p["fixture"] is not True or p["seq"] < 1 or p["decision"] not in DECISIONS
                or (p["prev"] is None) != (p["seq"] == 1) or (p["releases"] is None) != (p["decision"] == "Reject")):
            raise ValueError("inconsistent fields")
    except ValueError:
        return None, p
    return p, p


def evaluate(deliveries, trust, packages):
    """Judge the whole set at once, so arrival order cannot change which welds are held."""
    events, seen, streams, unplaced = [], {}, {}, []
    for ref, raw in deliveries:
        payload, key_id, problem = open_envelope(raw, trust)
        e = dict(ref=ref, key=key_id, signer=trust[key_id]["name"] if payload is not None else None, authentic=payload is not None,
                 status="quarantined", event=None, decision=None, package=None, weld=None, seq=None, decided_at=None, reason=None, releases=None,
                 digest=digest(payload) if payload is not None else None, reasons=[problem] if problem else [])
        events.append(e)
        if payload is None:
            continue
        # The key is part of the identity. Otherwise the wrong person signing the same text first would hide the real event.
        same = key_id, e["digest"]
        if same in seen:
            e.update(status="replay", reasons=[reason("REPLAY", "An exact copy of an earlier event. It is not counted again", [seen[same]])])
            continue
        seen[same] = ref
        p, loose = read_payload(payload)
        e.update({k: loose[k] for k in ("event", "decision", "package", "weld", "decided_at", "reason", "releases") if isinstance(loose.get(k), str)})
        place = packages.get((e["package"], e["weld"]))
        if place:
            streams.setdefault((e["package"], e["weld"]), []).append(e)
        elif e["decision"] != "Release":
            unplaced.append(e)
        if not p:
            e["reasons"].append(reason("BAD_PAYLOAD", "It is signed, but its fields are missing, extra or inconsistent"))
            continue
        e.update(seq=p["seq"], _prev=p["prev"])
        key, at = trust[key_id], moment(p["decided_at"])
        if p["signer"] != key_id:
            e["reasons"].append(reason("SIGNER_MISMATCH", "The event names a different signer from the key that signed it"))
        if key["revoked"]:
            e["reasons"].append(reason("KEY_REVOKED", f"Key {key_id} is revoked. Its own dates cannot be trusted"))
        elif not key["from"] <= at <= key["to"]:
            e["reasons"].append(reason("KEY_EXPIRED", f"Key {key_id} was not valid at {p['decided_at']}"))
        if p["decision"] not in key["may"]:
            e["reasons"].append(reason("NOT_AUTHORIZED", f"{key['name']} may not sign a {p['decision'].lower()}"))
        if not place:
            e["reasons"].append(reason("UNKNOWN_WELD", f"{p['package']} / {p['weld']} is not linked to an operation"))
        elif p["revision"] != place["revision"]:
            e["reasons"].append(reason("REVISION_MISMATCH", f"Signed for revision {p['revision']}, but {p['package']} is at revision {place['revision']}", [place["ref"]]))

    names = {}
    for e in events:
        if e["status"] != "replay" and not e["reasons"]:
            names.setdefault(e["event"], []).append(e)
    for name, group in names.items():
        if len(group) > 1:
            for e in group:
                e["reasons"].append(reason("CONFLICT", f"{name} is used by different events. None is chosen automatically", [o["ref"] for o in group if o is not e]))
                e["_chain"] = True

    welds, holds, known = [], [], {package for package, _ in packages}
    for place_key, place in packages.items():
        stream, pending = streams.get(place_key, []), {}
        follow_chain([e for e in stream if not e["reasons"]], [e for e in stream if e.get("_chain")], pending)
        # A rejection that cannot be accepted, or a broken sequence, needs a person. It never reads as clear.
        doubts = [e for e in stream if e["reasons"] and (e["decision"] != "Release" or e.get("_chain"))]
        # One that names no known weld could mean any weld in its package, or any weld at all if the package is unknown too.
        doubts += [e for e in unplaced if e["package"] == place["package"] or e["package"] not in known]
        mine = [dict(id=e["event"], ref=e["ref"], note=f"Signed QA rejection {e['event']}: {e['reason']}") for e in pending.values()]
        if doubts:
            mine.append(dict(id=f"REVIEW-{place['package']}/{place['weld']}", ref=", ".join(e["ref"] for e in doubts),
                             note=f"Signed evidence for {place['weld']} needs review: " + ", ".join(sorted({r["code"] for e in doubts for r in e["reasons"]}))))
        holds += [dict(h, blocks=place["operation"], column="weld", raw=place["weld"]) for h in mine]
        accepted = [e for e in stream if not e["reasons"]]
        welds.append(dict(place, status="Held" if mine else "Released" if accepted else "No accepted events", holds=mine))
    for e in events:
        if e["status"] != "replay" and not e["reasons"]:
            e["status"] = "accepted"
        for k in ("_prev", "_chain"):
            e.pop(k, None)
    return dict(events=events, welds=welds, holds=holds)


def follow_chain(good, already_broken, pending):
    """Accept events 1, 2, 3 while each names the one before. Stop at the first doubt."""
    def refuse(e, code, message, refs=()):
        e["reasons"].append(reason(code, message, refs))
        e["_chain"] = True

    slots = {}
    for e in good:
        slots.setdefault(e["seq"], []).append(e)
    for seq, group in slots.items():
        if len(group) > 1:
            for e in group:
                refuse(e, "CONFLICT", f"Different signed events both claim position {seq}. None is chosen automatically", [o["ref"] for o in group if o is not e])
    previous, expected, broken = None, 1, False
    for seq in sorted(slots):
        e = slots[seq][0]
        if e["reasons"]:
            broken = True
        elif broken or seq != expected:
            broken = True
            refuse(e, "MISSING_PRIOR", f"Position {seq} cannot be trusted until every earlier event is accepted")
        elif e["_prev"] != previous:
            broken = True
            refuse(e, "BROKEN_CHAIN", "It does not name the event accepted before it")
        elif e["decision"] == "Release" and e["releases"] not in pending:
            broken = True
            refuse(e, "BAD_LINK", f"{e['releases']} is not an open rejection on this weld")
        elif e["decision"] == "Release" and moment(e["decided_at"]) < moment(pending[e["releases"]]["decided_at"]):
            broken = True
            refuse(e, "BAD_LINK", "The release is dated before the rejection it names")
        else:
            if e["decision"] == "Release":
                del pending[e["releases"]]
            else:
                pending[e["event"]] = e
            previous, expected = e["digest"], seq + 1


def assess(through=None, root=WITNESS):
    """Read the log in file order and judge the first `through` deliveries."""
    if not AVAILABLE:
        raise Unavailable("Signed events need the optional cryptography package")
    try:
        trust_raw, package_raw = (root / "trust.json").read_bytes(), (root / "packages.csv").read_bytes()
        paths = sorted((root / "events").glob("*.json")) if (root / "events").is_dir() else []
        if len(paths) > MAX_EVENTS:
            raise ConfigError(f"events: more than {MAX_EVENTS} files")
        log = [(p.name, p.read_bytes()) for p in paths]
    except OSError as exc:
        raise ConfigError(f"witness: cannot be read ({type(exc).__name__})") from None
    count = len(log) if through is None else through
    if type(count) is not int or not 0 <= count <= len(log):
        raise ValueError(f"Choose 0 to {len(log)} received events")
    result = evaluate(log[:count], read_trust(trust_raw), read_packages(package_raw))
    parts = [trust_raw, package_raw, *(raw for _, raw in log[:count])]
    return dict(through=count, total=len(log), snapshot=hashlib.sha256("".join(digest(p) for p in parts).encode()).hexdigest()[:16], **result)
