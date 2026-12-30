"""Tests for v4.34: TV ticker CIVIC BACKING alert from civic_guarantees."""
from __future__ import annotations

from miniville import civic_guarantees, db as dbmod, tv


def test_tv_ticker_includes_latest_civic_backing():
    conn = dbmod.connect(":memory:")
    civic_guarantees.ensure_civic_guarantees_schema(conn)
    conn.execute(
        """INSERT INTO agents(id, name, age, alive, is_child, occupation, standing)
           VALUES (1, 'Mina', 42, 1, 0, 'nurse', 14),
                  (2, 'Aria', 29, 1, 0, 'baker', 6)"""
    )
    conn.execute(
        """INSERT INTO civic_guarantees(
               day, kind, guarantor_id, beneficiary_id, amount_cents, summary
           ) VALUES (12, 'peace_bond', 1, 2, 5000,
                     'Mina posted a $50.00 peace bond to cool the feud between Aria and Bram')"""
    )

    items = tv._broadcast_ticker(conn, 12 * 48)
    matches = [it for it in items if it.get("kind") == "civic_backing"]
    assert len(matches) == 1
    assert matches[0]["badge"] == "🛡️ CIVIC BACKING"
    assert matches[0]["agent_id"] == 1
    assert "peace bond" in matches[0]["text"]
    assert matches[0]["time"] == "Day 13"
