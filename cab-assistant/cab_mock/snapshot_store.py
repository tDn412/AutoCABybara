"""Immutable BO snapshot persistence helpers."""
import hashlib
import json


def _canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def snapshot_hash(snapshot):
    identity = dict(snapshot)
    identity.pop("captured_at", None)
    return hashlib.sha256(_canonical(identity).encode("utf-8")).hexdigest()


def save_snapshot(db, snapshot):
    """Persist once and return the exact payload bound to this snapshot ID."""
    content_hash = snapshot_hash(snapshot)
    row = db.execute(
        "SELECT payload_hash,payload FROM cab_source_snapshot WHERE snapshot_id=?",
        (snapshot["snapshot_id"],),
    ).fetchone()
    if row:
        if row["payload_hash"] != content_hash:
            raise ValueError("Snapshot ID trùng nhưng nội dung hồ sơ khác nhau.")
        return json.loads(row["payload"])
    db.execute(
        """INSERT INTO cab_source_snapshot
           (snapshot_id,cr_id,source_revision,parse_id,payload_hash,payload,captured_at)
           VALUES (?,?,?,?,?,?,?)""",
        (snapshot["snapshot_id"], snapshot["source_cr_id"], snapshot["source_revision"],
         snapshot["parse_id"], content_hash, _canonical(snapshot), snapshot["captured_at"]),
    )
    return snapshot
