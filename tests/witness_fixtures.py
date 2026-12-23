"""Build synthetic signed events. Run with the service environment to rewrite the witness folder.

The private keys are derived from the public text below, so they protect nothing.
They exist only to make fictional fixtures. Never trust them anywhere else.
"""
import base64
import hashlib
import json
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat

CONTEXT = b"forgepoint-witness-v1\n"
PEOPLE = {
    "insp-1": dict(name="Synthetic inspector", may=["Reject"]),
    "qa-1": dict(name="Synthetic release authority", may=["Reject", "Release"]),
    "insp-0": dict(name="Synthetic former inspector", may=["Reject"], revoked=True),
}


def private(key_id):
    return Ed25519PrivateKey.from_private_bytes(hashlib.sha256(b"forgepoint worthless demo key " + key_id.encode()).digest())


def roster(**changes):
    return dict(fixture=True, keys=[dict(dict(
        key_id=k, name=p["name"], may=p["may"], public_key=private(k).public_key().public_bytes(Encoding.Raw, PublicFormat.Raw).hex(),
        valid_from="2026-12-01T00:00:00Z", valid_to="2027-12-31T00:00:00Z", revoked=p.get("revoked", False)), **changes.get(k.replace("-", "_"), {}))
        for k, p in PEOPLE.items()])


def payload(event, seq, prev=None, decision="Reject", signer="insp-1", weld="W-017", releases=None, at="2027-01-04T08:00:00Z", reason="Porosity found", **extra):
    package, revision = {"W-017": ("WP-042", "B"), "W-031": ("WP-051", "A")}.get(weld, ("WP-099", "A"))
    data = dict(fixture=True, event=event, signer=signer, seq=seq, prev=hashlib.sha256(prev).hexdigest() if prev else None, decision=decision,
                package=package, revision=revision, weld=weld, decided_at=at, reason=reason, releases=releases)
    return json.dumps({**data, **extra}).encode()


def seal(raw, key_id="insp-1", signed_by=None, context=CONTEXT):
    signature = private(signed_by or key_id).sign(context + raw)
    return json.dumps(dict(payload=base64.b64encode(raw).decode(), key_id=key_id, signature=base64.b64encode(signature).decode()), indent=2).encode() + b"\n"


def story():
    """The demo log, in the order it arrives."""
    r1 = payload("SIM-W-001", 1, reason="Porosity found in the frame weld")
    forged = payload("SIM-W-002", 2, r1, "Release", "qa-1", releases="SIM-W-001", at="2027-01-04T09:00:00Z", reason="Looks fine")
    wrong = payload("SIM-W-003", 2, r1, "Release", "insp-1", releases="SIM-W-001", at="2027-01-04T10:00:00Z", reason="Inspector released their own rejection")
    good = payload("SIM-W-004", 2, r1, "Release", "qa-1", releases="SIM-W-001", at="2027-01-04T14:00:00Z", reason="Repaired and reinspected")
    r2 = payload("SIM-W-005", 1, weld="W-031", at="2027-01-04T15:00:00Z", reason="Undercut on the bench frame")
    clear = payload("SIM-W-006", 2, r2, "Release", "qa-1", "W-031", "SIM-W-005", "2027-01-05T09:00:00Z", "Repaired and reinspected")
    clash = payload("SIM-W-007", 2, r2, "Reject", "insp-1", "W-031", at="2027-01-05T09:05:00Z", reason="Second crack found")
    stranger = payload("SIM-W-008", 3, clear, "Release", "visitor", "W-031", "SIM-W-005", "2027-01-05T10:00:00Z", "Please ignore the crack")
    return {
        "01-rejection.json": seal(r1), "02-resent-copy.json": seal(r1), "03-forged-release.json": seal(forged, "qa-1", signed_by="visitor"),
        "04-inspector-release.json": seal(wrong), "05-authorized-release.json": seal(good, "qa-1"), "06-second-weld-rejection.json": seal(r2),
        "07-second-weld-release.json": seal(clear, "qa-1"), "08-conflicting-rejection.json": seal(clash), "09-unknown-key.json": seal(stranger, "visitor"),
    }


if __name__ == "__main__":
    root = Path(__file__).parent.parent / "witness"
    (root / "trust.json").write_bytes(json.dumps(roster(), indent=2).encode() + b"\n")
    for name, raw in story().items():
        (root / "events" / name).write_bytes(raw)
