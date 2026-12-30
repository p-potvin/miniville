"""O(1) indexed SQLite pairwise trust & relationship lookup (v2.27, v5.03)."""
from __future__ import annotations

import sqlite3
from typing import Any


def inspect_pair(conn: sqlite3.Connection, a_id: int, b_id: int) -> dict[str, Any]:
    """Return directed trust_scores and base relationship row between two residents."""
    aid, bid = int(a_id), int(b_id)
    lo, hi = min(aid, bid), max(aid, bid)

    names = {
        int(r["id"]): str(r["name"])
        for r in conn.execute(
            "SELECT id, name FROM agents WHERE id IN (?, ?)",
            (aid, bid),
        ).fetchall()
    }

    rel_row = conn.execute(
        """SELECT familiarity, affinity, romance, label, interactions, last_met_tick
           FROM relationships
           WHERE a_id = ? AND b_id = ?""",
        (lo, hi),
    ).fetchone()

    def _dir(src: int, dst: int) -> dict[str, Any]:
        row = conn.execute(
            """SELECT trust, reliability, grudge, last_updated_day, reason
               FROM trust_scores
               WHERE a_id = ? AND b_id = ?""",
            (src, dst),
        ).fetchone()
        if not row:
            return {
                "trust": 50.0,
                "reliability": 50.0,
                "grudge": 0.0,
                "last_updated_day": 0,
                "reason": "none",
                "recorded": False,
            }
        return {
            "trust": round(float(row["trust"]), 2),
            "reliability": round(float(row["reliability"]), 2),
            "grudge": round(float(row["grudge"]), 2),
            "last_updated_day": int(row["last_updated_day"]),
            "reason": str(row["reason"] or "unspecified"),
            "recorded": True,
        }

    ab = _dir(aid, bid)
    ba = _dir(bid, aid)
    return {
        "a_id": aid,
        "a_name": names.get(aid, f"Agent {aid}"),
        "b_id": bid,
        "b_name": names.get(bid, f"Agent {bid}"),
        "a_to_b": ab,
        "b_to_a": ba,
        "mutual_trust": round((ab["trust"] + ba["trust"]) / 2.0, 2),
        "asymmetry": round(abs(ab["trust"] - ba["trust"]), 2),
        "relationship": (
            {
                "label": str(rel_row["label"]),
                "familiarity": round(float(rel_row["familiarity"]), 2),
                "affinity": round(float(rel_row["affinity"]), 2),
                "romance": round(float(rel_row["romance"]), 2),
                "interactions": int(rel_row["interactions"]),
                "last_met_tick": int(rel_row["last_met_tick"]),
            }
            if rel_row
            else None
        ),
    }


def pair_summary(conn: sqlite3.Connection, a_id: int, b_id: int) -> dict[str, Any]:
    """Classify the pairwise dynamic and flag one-sided grudges."""
    data = inspect_pair(conn, a_id, b_id)
    ab = data["a_to_b"]
    ba = data["b_to_a"]
    g_ab = float(ab["grudge"])
    g_ba = float(ba["grudge"])
    has_secret_grudge = min(g_ab, g_ba) == 0.0 and max(g_ab, g_ba) >= 5.0

    if ab["trust"] >= 65.0 and ba["trust"] >= 65.0 and g_ab == 0.0 and g_ba == 0.0:
        status = "mutual_bond"
    elif g_ab >= 5.0 and g_ba >= 5.0:
        status = "mutual_feud"
    elif data["asymmetry"] >= 15.0:
        status = "lopsided"
    else:
        status = "neutral"

    return {
        **data,
        "status": status,
        "has_secret_grudge": has_secret_grudge,
    }
