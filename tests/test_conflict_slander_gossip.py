"""Tests for negative gossip_items logged when a rival slanders someone."""
from miniville import conflict, gossip, trust_ledger
from miniville import db as dbmod
from miniville.rng import rng_for


def _find_seed(a: int, b: int, day: int) -> str:
    for i in range(500):
        s = f"sl-{i}"
        if rng_for(s, "slander", a, b, day).random() < conflict.SLANDER_P_DAY:
            return s
    raise RuntimeError("No triggering seed found")


def test_slander_logs_negative_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        ids = []
        for name in ("Rival A", "Rival B"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 30, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])

        lo, hi = sorted(ids)
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, -30.0, 40.0, 'rival')",
            (lo, hi),
        )
        seed = _find_seed(lo, hi, day=3)
        told = conflict.slanders(conn, tick=3 * 48, seed=seed)
        assert told == 1

        rows = conn.execute(
            "SELECT source_id, subject_id, sentiment FROM gossip_items"
        ).fetchall()
        assert len(rows) == 1
        assert rows[0]["sentiment"] == "negative"
        assert rows[0]["subject_id"] in (lo, hi)
    finally:
        conn.close()
