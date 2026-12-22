"""Town Chess & Tabletop League (v0.71).

Every 4-7 days, residents gather at the library, cafe, or tavern for rated
chess, cribbage, Go, checkers, bridge, or backgammon matches. Elo ratings
persist in ``tabletop_ratings`` while match history lives in
``tabletop_matches``. Friendly stakes transfer strictly wallet-to-wallet
(``loser -> winner``, 100% conserved); monthly tournaments award a small
purse from ``town_account`` only when the town balance is safely above
``PURSE_GATE_CENTS``.
"""
from __future__ import annotations

import json
import sqlite3
from typing import Any

from .events import MAJOR, NOTABLE, emit
from .rng import rng_for
from .seasons import date_of, season_of
from .timekeeper import TICKS_PER_DAY

BASE_ELO = 1200
ELO_K = 24
MIN_CADENCE_DAYS = 4
MAX_CADENCE_DAYS = 7
P_SCHEDULE_IN_WINDOW = 0.45

STAKE_CENTS = 300
MIN_STAKE_WALLET_CENTS = 2_000
TOURNAMENT_INTERVAL_DAYS = 28
TOURNAMENT_PURSE_CENTS = 2_500
PURSE_GATE_CENTS = 500_000

GAME_KINDS: tuple[tuple[str, str], ...] = (
    ("chess", "Chess"),
    ("cribbage", "Cribbage"),
    ("go", "Go"),
    ("checkers", "Checkers"),
    ("bridge", "Bridge"),
    ("backgammon", "Backgammon"),
)

TABLETOP_KEYWORDS = frozenset({
    "chess", "games", "strategy", "reading", "math", "logic",
    "puzzles", "cards", "cribbage", "history", "teaching",
})

PREFERRED_VENUES = (
    "Miniville Public Library",
    "The Scenic Bean",
    "Old Mill Tavern",
    "Miniville Community Center",
)


def ensure_tabletop_schema(conn: sqlite3.Connection) -> None:
    """Create tabletop league tables and indexes if absent."""
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tabletop_ratings (
            agent_id INTEGER PRIMARY KEY REFERENCES agents(id),
            elo      INTEGER NOT NULL DEFAULT 1200,
            wins     INTEGER NOT NULL DEFAULT 0,
            losses   INTEGER NOT NULL DEFAULT 0,
            draws    INTEGER NOT NULL DEFAULT 0,
            last_day INTEGER NOT NULL DEFAULT 0
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS tabletop_matches (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            day         INTEGER NOT NULL,
            year        INTEGER NOT NULL,
            season      TEXT NOT NULL,
            game_kind   TEXT NOT NULL,
            player_a_id INTEGER NOT NULL REFERENCES agents(id),
            player_b_id INTEGER NOT NULL REFERENCES agents(id),
            winner_id   INTEGER REFERENCES agents(id),
            is_draw     INTEGER NOT NULL DEFAULT 0,
            place_id    INTEGER REFERENCES places(id),
            prize_cents INTEGER NOT NULL DEFAULT 0,
            stakes_kind TEXT NOT NULL DEFAULT 'friendly',
            summary     TEXT NOT NULL DEFAULT ''
        )
        """
    )
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_tabletop_matches_day ON tabletop_matches(day DESC)"
    )


def _pick_venue(conn: sqlite3.Connection, r) -> tuple[int | None, str]:
    found: list[tuple[int, str]] = []
    for nm in PREFERRED_VENUES:
        row = conn.execute(
            "SELECT id, name FROM places WHERE name = ? LIMIT 1", (nm,)
        ).fetchone()
        if row:
            found.append((int(row["id"]), str(row["name"])))
    if not found:
        rows = conn.execute(
            "SELECT id, name FROM places WHERE kind IN ('public', 'civic', 'food', 'leisure') "
            "ORDER BY id ASC LIMIT 6"
        ).fetchall()
        found = [(int(x["id"]), str(x["name"])) for x in rows]
    if not found:
        return None, "Town Square"
    return r.choice(found)


def _score_affinity(row: sqlite3.Row) -> int:
    score = 0
    for raw in (row["hobbies_json"], row["skills_json"], row["traits_json"]):
        try:
            items = json.loads(raw or "[]")
        except (TypeError, ValueError):
            items = []
        if isinstance(items, dict):
            items = list(items.keys()) + list(items.values())
        for it in items:
            words = {w.strip(",.").lower() for w in str(it).split()}
            if words & TABLETOP_KEYWORDS:
                score += 1
    return score


def _pick_players(conn: sqlite3.Connection, r) -> tuple[dict[str, Any], dict[str, Any]] | None:
    rows = conn.execute(
        """SELECT a.id, a.name, a.hobbies_json, a.skills_json, a.traits_json,
                  COALESCE(s.money_cents, 0) AS money_cents,
                  COALESCE(t.elo, ?) AS elo
           FROM agents a
           LEFT JOIN agent_state s ON s.agent_id = a.id
           LEFT JOIN tabletop_ratings t ON t.agent_id = a.id
           WHERE a.alive = 1 AND a.is_child = 0
           ORDER BY a.id ASC""",
        (BASE_ELO,),
    ).fetchall()
    if len(rows) < 2:
        return None
    weighted = []
    for row in rows:
        w = 1 + _score_affinity(row) * 2
        if row["elo"] != BASE_ELO:
            w += 2
        weighted.append((row, w))
    total = sum(w for _, w in weighted)

    def draw_one(exclude_id: int | None = None) -> sqlite3.Row:
        avail = [(row, w) for row, w in weighted if row["id"] != exclude_id]
        t = sum(w for _, w in avail)
        pick = r.uniform(0, t)
        acc = 0.0
        for row, w in avail:
            acc += w
            if acc >= pick:
                return row
        return avail[-1][0]

    p_a = draw_one()
    p_b = draw_one(exclude_id=int(p_a["id"]))
    return (
        {"id": int(p_a["id"]), "name": str(p_a["name"]), "elo": int(p_a["elo"]), "money_cents": int(p_a["money_cents"])},
        {"id": int(p_b["id"]), "name": str(p_b["name"]), "elo": int(p_b["elo"]), "money_cents": int(p_b["money_cents"])},
    )


def _elo_update(elo_a: int, elo_b: int, score_a: float) -> tuple[int, int]:
    exp_a = 1.0 / (1.0 + 10.0 ** ((elo_b - elo_a) / 400.0))
    exp_b = 1.0 - exp_a
    new_a = round(elo_a + ELO_K * (score_a - exp_a))
    new_b = round(elo_b + ELO_K * ((1.0 - score_a) - exp_b))
    return int(new_a), int(new_b)


def _upsert_rating(
    conn: sqlite3.Connection, agent_id: int, elo: int, day: int, win: int = 0, loss: int = 0, draw: int = 0
) -> None:
    conn.execute(
        """INSERT INTO tabletop_ratings (agent_id, elo, wins, losses, draws, last_day)
           VALUES (?, ?, ?, ?, ?, ?)
           ON CONFLICT(agent_id) DO UPDATE SET
               elo = excluded.elo,
               wins = tabletop_ratings.wins + excluded.wins,
               losses = tabletop_ratings.losses + excluded.losses,
               draws = tabletop_ratings.draws + excluded.draws,
               last_day = excluded.last_day""",
        (agent_id, elo, win, loss, draw, day),
    )


def daily_tabletop(conn: sqlite3.Connection, day: int, seed: str, force: bool = False) -> dict[str, Any]:
    """Potentially run a rated tabletop league match or monthly tournament."""
    ensure_tabletop_schema(conn)
    existing = conn.execute(
        "SELECT id FROM tabletop_matches WHERE day = ? LIMIT 1", (day,)
    ).fetchone()
    if existing and not force:
        return {"played": False, "reason": "already_played"}

    is_tournament = (day > 0 and day % TOURNAMENT_INTERVAL_DAYS == 0)
    r = rng_for(seed, f"tabletop:{day}")

    if not force and not is_tournament:
        last = conn.execute("SELECT MAX(day) AS d FROM tabletop_matches").fetchone()
        last_day = int(last["d"]) if last and last["d"] is not None else -MAX_CADENCE_DAYS
        gap = day - last_day
        if gap < MIN_CADENCE_DAYS:
            return {"played": False, "reason": "cooldown"}
        if gap < MAX_CADENCE_DAYS and r.random() > P_SCHEDULE_IN_WINDOW:
            return {"played": False, "reason": "skipped"}

    picked = _pick_players(conn, r)
    if not picked:
        return {"played": False, "reason": "not_enough_players"}
    p_a, p_b = picked

    game_kind, game_label = r.choice(GAME_KINDS)
    place_id, place_name = _pick_venue(conn, r)
    year = date_of(day)[0]
    season = season_of(day)

    exp_a = 1.0 / (1.0 + 10.0 ** ((p_b["elo"] - p_a["elo"]) / 400.0))
    roll = r.random()
    is_draw = False
    if 0.44 <= roll <= 0.54 and not is_tournament:
        is_draw = True
        score_a = 0.5
        winner, loser = None, None
    elif roll < exp_a:
        score_a = 1.0
        winner, loser = p_a, p_b
    else:
        score_a = 0.0
        winner, loser = p_b, p_a

    new_elo_a, new_elo_b = _elo_update(p_a["elo"], p_b["elo"], score_a)
    _upsert_rating(
        conn, p_a["id"], new_elo_a, day,
        win=1 if (not is_draw and score_a == 1.0) else 0,
        loss=1 if (not is_draw and score_a == 0.0) else 0,
        draw=1 if is_draw else 0,
    )
    _upsert_rating(
        conn, p_b["id"], new_elo_b, day,
        win=1 if (not is_draw and score_a == 0.0) else 0,
        loss=1 if (not is_draw and score_a == 1.0) else 0,
        draw=1 if is_draw else 0,
    )

    prize_cents = 0
    stakes_kind = "prestige"
    if not is_draw and winner and loser:
        if is_tournament:
            town_row = conn.execute(
                "SELECT balance_cents FROM town_account WHERE id = 1"
            ).fetchone()
            if town_row and int(town_row["balance_cents"]) >= PURSE_GATE_CENTS:
                conn.execute(
                    "UPDATE town_account SET balance_cents = balance_cents - ? WHERE id = 1",
                    (TOURNAMENT_PURSE_CENTS,),
                )
                conn.execute(
                    "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                    (TOURNAMENT_PURSE_CENTS, winner["id"]),
                )
                prize_cents = TOURNAMENT_PURSE_CENTS
                stakes_kind = "town_purse"
        elif (
            loser["money_cents"] >= MIN_STAKE_WALLET_CENTS
            and winner["money_cents"] >= 0
            and r.random() < 0.65
        ):
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents - ? WHERE agent_id = ?",
                (STAKE_CENTS, loser["id"]),
            )
            conn.execute(
                "UPDATE agent_state SET money_cents = money_cents + ? WHERE agent_id = ?",
                (STAKE_CENTS, winner["id"]),
            )
            prize_cents = STAKE_CENTS
            stakes_kind = "friendly_stake"

    # Needs & morale nudges
    if is_draw:
        for pid in (p_a["id"], p_b["id"]):
            conn.execute(
                "UPDATE agent_state SET fun = MIN(100, fun + 4), social = MIN(100, social + 2), "
                "stress = MAX(0, stress - 1) WHERE agent_id = ?",
                (pid,),
            )
        summary = (
            f"Hard-fought {game_label} draw between {p_a['name']} and {p_b['name']} "
            f"at {place_name}."
        )
    else:
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 5), social = MIN(100, social + 2), "
            "stress = MAX(0, stress - 2) WHERE agent_id = ?",
            (winner["id"],),
        )
        conn.execute(
            "UPDATE agent_state SET fun = MIN(100, fun + 2), social = MIN(100, social + 2), "
            "stress = MIN(100, stress + 1) WHERE agent_id = ?",
            (loser["id"],),
        )
        if stakes_kind == "town_purse":
            summary = (
                f"{winner['name']} won the monthly {game_label} tournament over "
                f"{loser['name']} at {place_name} (${prize_cents / 100:.2f} purse)."
            )
        elif stakes_kind == "friendly_stake":
            summary = (
                f"{winner['name']} defeated {loser['name']} at {game_label} "
                f"at {place_name} (${prize_cents / 100:.2f} friendly stake)."
            )
        else:
            summary = (
                f"{winner['name']} defeated {loser['name']} at {game_label} at {place_name}."
            )

    conn.execute(
        """INSERT INTO tabletop_matches
           (day, year, season, game_kind, player_a_id, player_b_id, winner_id,
            is_draw, place_id, prize_cents, stakes_kind, summary)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            day, year, season, game_kind, p_a["id"], p_b["id"],
            winner["id"] if winner else None,
            1 if is_draw else 0,
            place_id, prize_cents, stakes_kind, summary,
        ),
    )

    emit(
        conn,
        day * TICKS_PER_DAY,
        "tabletop_match",
        place_id=place_id,
        a=winner["id"] if winner else p_a["id"],
        b=loser["id"] if loser else p_b["id"],
        importance=MAJOR if stakes_kind == "town_purse" else NOTABLE,
        game_kind=game_kind,
        stakes_kind=stakes_kind,
        prize_cents=prize_cents,
        is_draw=is_draw,
        summary=summary,
    )

    return {
        "played": True,
        "game_kind": game_kind,
        "winner_id": winner["id"] if winner else None,
        "is_draw": is_draw,
        "stakes_kind": stakes_kind,
        "prize_cents": prize_cents,
        "summary": summary,
    }


def list_matches(conn: sqlite3.Connection, limit: int = 20) -> list[dict[str, Any]]:
    ensure_tabletop_schema(conn)
    rows = conn.execute(
        """SELECT m.*, pa.name AS player_a_name, pb.name AS player_b_name,
                  pw.name AS winner_name, p.name AS place_name
           FROM tabletop_matches m
           LEFT JOIN agents pa ON pa.id = m.player_a_id
           LEFT JOIN agents pb ON pb.id = m.player_b_id
           LEFT JOIN agents pw ON pw.id = m.winner_id
           LEFT JOIN places p ON p.id = m.place_id
           ORDER BY m.day DESC, m.id DESC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def leaderboard(conn: sqlite3.Connection, limit: int = 12) -> list[dict[str, Any]]:
    ensure_tabletop_schema(conn)
    rows = conn.execute(
        """SELECT t.*, a.name AS agent_name
           FROM tabletop_ratings t
           JOIN agents a ON a.id = t.agent_id
           WHERE a.alive = 1
           ORDER BY t.elo DESC, t.wins DESC, t.agent_id ASC
           LIMIT ?""",
        (limit,),
    ).fetchall()
    return [dict(r) for r in rows]


def tabletop_summary(conn: sqlite3.Connection) -> dict[str, Any]:
    ensure_tabletop_schema(conn)
    stats = conn.execute(
        """SELECT COUNT(*) AS total_matches,
                  COALESCE(SUM(prize_cents), 0) AS total_prize_cents,
                  COALESCE(SUM(CASE WHEN is_draw = 1 THEN 1 ELSE 0 END), 0) AS total_draws,
                  COALESCE(SUM(CASE WHEN stakes_kind = 'town_purse' THEN 1 ELSE 0 END), 0) AS tournaments
           FROM tabletop_matches"""
    ).fetchone()
    players = conn.execute("SELECT COUNT(*) AS n FROM tabletop_ratings").fetchone()
    return {
        "total_matches": int(stats["total_matches"]) if stats else 0,
        "total_players": int(players["n"]) if players else 0,
        "total_draws": int(stats["total_draws"]) if stats else 0,
        "tournaments": int(stats["tournaments"]) if stats else 0,
        "total_prize_cents": int(stats["total_prize_cents"]) if stats else 0,
        "leaderboard": leaderboard(conn, limit=10),
        "matches": list_matches(conn, limit=20),
    }
