"""Tests for positive gossip_items credit when a mediator brokers a truce."""
from miniville import db as dbmod
from miniville import gossip, reconciliation, trust_ledger


def test_reconciliation_truce_logs_positive_gossip_for_mediator(tmp_path):
    conn = dbmod.connect(tmp_path / "t.db")
    try:
        trust_ledger.ensure_trust_schema(conn)
        gossip.ensure_gossip_schema(conn)
        ids = []
        for name in ("Feud A", "Feud B", "Mediator"):
            conn.execute(
                "INSERT INTO agents (name, age, alive, is_child, standing) VALUES (?, 35, 1, 0, 50)",
                (name,),
            )
            ids.append(conn.execute("SELECT last_insert_rowid()").fetchone()[0])
        a, b, med = ids
        lo, hi = sorted((a, b))
        conn.execute(
            "INSERT INTO relationships (a_id, b_id, affinity, familiarity, label) VALUES (?, ?, -20.0, 50.0, 'rival')",
            (lo, hi),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 30.0, 50.0, 20.0)",
            (a, b),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 75.0, 75.0, 0.0)",
            (a, med),
        )
        conn.execute(
            "INSERT INTO trust_scores (a_id, b_id, trust, reliability, grudge) VALUES (?, ?, 75.0, 75.0, 0.0)",
            (b, med),
        )

        res = reconciliation.daily_reconciliations(conn, day=3)
        assert res["truces"] == 1
        g = conn.execute(
            "SELECT subject_id, sentiment, summary FROM gossip_items WHERE subject_id = ?",
            (med,),
        ).fetchall()
        assert len(g) == 1
        assert g[0]["sentiment"] == "positive"
        assert "mediated a truce" in g[0]["summary"]
    finally:
        conn.close()
