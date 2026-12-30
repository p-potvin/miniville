"""Tests for betrayal trust_ledger scars and scandal gossip in favors.spouse_discovery."""
from miniville import db as dbmod
from miniville import favors, gossip, trust_ledger
from miniville.rng import rng_for


def _find_triggering_seed(ev_id: int, cheater: int, day: int) -> str:
    for i in range(500):
        s = f"seed-{i}"
        if rng_for(s, "betrayal", ev_id, cheater, day).random() < favors.P_DISCOVERY:
            return s
    raise RuntimeError("No triggering seed found")


def test_spouse_discovery_scars_trust_and_logs_scandal_gossip(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        ids = []
        for name, ms in [("Cheater", "married_present"), ("Spouse", "married_present"), ("Fling", "never_married")]:
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, marital_status, standing) "
                "VALUES (?, 32, 1, 0, ?, 50)",
                (name, ms),
            )
            aid = conn.execute("SELECT last_insert_rowid()").fetchone()[0]
            conn.execute(
                "INSERT INTO agent_state (agent_id, mood, stress, money_cents) VALUES (?, 'content', 10.0, 5000)",
                (aid,),
            )
            ids.append(aid)

        cheater, spouse, fling = ids
        lo, hi = min(cheater, spouse), max(cheater, spouse)
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, 70.0, 80.0, 'spouse')",
            (lo, hi),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 80.0, 80.0, 0.0)",
            (spouse, cheater),
        )
        conn.execute(
            "INSERT INTO events (tick, day, kind, a_id, b_id, importance) VALUES (48, 1, 'affair', ?, ?, 2)",
            (cheater, fling),
        )
        ev_id = conn.execute("SELECT last_insert_rowid()").fetchone()[0]

        seed = _find_triggering_seed(ev_id, cheater, day=2)
        n = favors.spouse_discovery(conn, tick=2 * 48, seed=seed)
        assert n == 1

        row = conn.execute(
            "SELECT trust, reliability, grudge FROM trust_scores WHERE a_id = ? AND b_id = ?",
            (spouse, cheater),
        ).fetchone()
        assert abs(float(row["trust"]) - 45.0) < 1e-6
        assert abs(float(row["reliability"]) - 55.0) < 1e-6
        assert abs(float(row["grudge"]) - 30.0) < 1e-6

        g = conn.execute(
            "SELECT subject_id, sentiment FROM gossip_items WHERE subject_id = ?",
            (cheater,),
        ).fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "negative"
    finally:
        conn.close()
