"""Emergent Social Cliques & Village Coalitions (v1.05).

Every 7 days, detects tight-knit social circles from the strongest SQLite
`relationships` edges (`affinity >= 50.0`) using a tiny bounded union-find
over at most 300 edges—no numpy, no networkx, negligible RAM footprint.

Stores snapshots in `social_cliques` and `clique_members` so UI/TV and CLI
queries read indexed rows directly.
"""
from __future__ import annotations

import sqlite3
from collections import defaultdict
from typing import Any

from .events import NOTABLE, emit
from .timekeeper import TICKS_PER_DAY

CADENCE_DAYS = 7
MIN_EDGE_AFFINITY = 50.0
MIN_CLIQUE_SIZE = 3
MAX_STRONG_EDGES = 300
MAX_CLIQUES_STORED = 12

CIRCLE_SUFFIXES: tuple[str, ...] = (
    "Circle",
    "Fellowship",
    "Collective",
    "Coalition",
    "Table",
    "Guild",
)


def ensure_coalitions_schema(conn: sqlite3.Connection) -> None:
    """Create `social_cliques` and `clique_members` tables and indexes."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS social_cliques (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            day          INTEGER NOT NULL,
            name         TEXT NOT NULL,
            size         INTEGER NOT NULL,
            avg_affinity REAL NOT NULL DEFAULT 0.0,
            avg_trust    REAL NOT NULL DEFAULT 50.0,
            summary      TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS clique_members (
            clique_id INTEGER NOT NULL REFERENCES social_cliques(id) ON DELETE CASCADE,
            agent_id  INTEGER NOT NULL REFERENCES agents(id),
            PRIMARY KEY (clique_id, agent_id)
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_social_cliques_day ON social_cliques(day DESC)"
    )


def _find(parent: dict[int, int], x: int) -> int:
    while parent[x] != x:
        parent[x] = parent[parent[x]]
        x = parent[x]
    return x


def _union(parent: dict[int, int], a: int, b: int) -> None:
    ra, rb = _find(parent, a), _find(parent, b)
    if ra != rb:
        if ra < rb:
            parent[rb] = ra
        else:
            parent[ra] = rb


def recompute_coalitions(
    conn: sqlite3.Connection,
    day: int,
    seed: str = "",
    force: bool = False,
) -> dict[str, Any]:
    """Recompute emergent social cliques on cadence or when `force=True`."""
    ensure_coalitions_schema(conn)
    if not force:
        last = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
        if last and last["d"] is not None and (day - int(last["d"])) < CADENCE_DAYS:
            return {"updated": False, "reason": "cooldown", "cliques": 0}

    edges = conn.execute(
        """
        SELECT r.a_id, r.b_id, r.affinity
        FROM relationships r
        JOIN agents a ON a.id = r.a_id AND a.alive = 1
        JOIN agents b ON b.id = r.b_id AND b.alive = 1
        WHERE r.affinity >= ?
        ORDER BY r.affinity DESC
        LIMIT ?
        """,
        (MIN_EDGE_AFFINITY, MAX_STRONG_EDGES),
    ).fetchall()

    if not edges:
        return {"updated": False, "reason": "no_strong_edges", "cliques": 0}

    parent: dict[int, int] = {}
    edge_aff: list[tuple[int, int, float]] = []
    for row in edges:
        a_id, b_id, aff = int(row["a_id"]), int(row["b_id"]), float(row["affinity"])
        parent.setdefault(a_id, a_id)
        parent.setdefault(b_id, b_id)
        _union(parent, a_id, b_id)
        edge_aff.append((a_id, b_id, aff))

    comps: dict[int, list[int]] = defaultdict(list)
    for node in parent:
        comps[_find(parent, node)].append(node)

    # Sort largest components first, bounded to MAX_CLIQUES_STORED
    groups = sorted(
        (sorted(members) for members in comps.values() if len(members) >= MIN_CLIQUE_SIZE),
        key=lambda m: (-len(m), m[0]),
    )[:MAX_CLIQUES_STORED]

    if not groups:
        return {"updated": False, "reason": "no_cliques", "cliques": 0}

    # Replace snapshot for this day so repeated force calls remain clean
    old_ids = [
        int(r["id"])
        for r in conn.execute("SELECT id FROM social_cliques WHERE day = ?", (day,)).fetchall()
    ]
    for oid in old_ids:
        conn.execute("DELETE FROM clique_members WHERE clique_id = ?", (oid,))
    conn.execute("DELETE FROM social_cliques WHERE day = ?", (day,))

    created = 0
    for idx, members in enumerate(groups):
        mset = set(members)
        affs = [aff for a, b, aff in edge_aff if a in mset and b in mset]
        avg_aff = round(sum(affs) / len(affs), 1) if affs else 0.0

        avg_trust = 50.0
        try:
            placeholders = ",".join("?" for _ in members)
            trow = conn.execute(
                f"SELECT AVG(trust) AS t FROM trust_scores WHERE a_id IN ({placeholders}) AND b_id IN ({placeholders})",
                members + members,
            ).fetchone()
            if trow and trow["t"] is not None:
                avg_trust = round(float(trow["t"]), 1)
        except sqlite3.OperationalError:
            pass

        names = [
            str(r["name"])
            for r in conn.execute(
                f"SELECT name FROM agents WHERE id IN ({','.join('?' for _ in members)}) ORDER BY id ASC LIMIT 3",
                members,
            ).fetchall()
        ]
        lead_first = names[0].split()[0] if names else f"Group {idx + 1}"
        suffix = CIRCLE_SUFFIXES[(idx + members[0]) % len(CIRCLE_SUFFIXES)]
        cname = f"{lead_first}'s {suffix}"
        summary = (
            f"{cname} ({len(members)} residents, avg affinity {avg_aff}, trust {avg_trust}): "
            f"{', '.join(names)}" + ("..." if len(members) > 3 else "")
        )

        cur = conn.execute(
            """
            INSERT INTO social_cliques (day, name, size, avg_affinity, avg_trust, summary)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (day, cname, len(members), avg_aff, avg_trust, summary),
        )
        cid = int(cur.lastrowid)
        conn.executemany(
            "INSERT OR IGNORE INTO clique_members (clique_id, agent_id) VALUES (?, ?)",
            [(cid, m) for m in members],
        )
        created += 1

    emit(
        conn, day * TICKS_PER_DAY, "coalitions_updated",
        importance=NOTABLE, cliques=created, summary=f"Updated {created} village social circles.",
    )
    return {"updated": True, "cliques": created}


def list_cliques(conn: sqlite3.Connection, limit: int = 12) -> list[dict[str, Any]]:
    ensure_coalitions_schema(conn)
    last = conn.execute("SELECT MAX(day) AS d FROM social_cliques").fetchone()
    if not last or last["d"] is None:
        return []
    rows = conn.execute(
        """
        SELECT * FROM social_cliques
        WHERE day = ?
        ORDER BY size DESC, avg_affinity DESC
        LIMIT ?
        """,
        (int(last["d"]), limit),
    ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = dict(row)
        mrows = conn.execute(
            """
            SELECT a.id, a.name
            FROM clique_members cm
            JOIN agents a ON a.id = cm.agent_id
            WHERE cm.clique_id = ?
            ORDER BY a.id ASC
            LIMIT 20
            """,
            (item["id"],),
        ).fetchall()
        item["members"] = [dict(mr) for mr in mrows]
        result.append(item)
    return result


def coalitions_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    cliques = list_cliques(conn, limit=12)
    return {
        "total_cliques": len(cliques),
        "largest_size": max((c["size"] for c in cliques), default=0),
        "cliques": cliques,
    }
