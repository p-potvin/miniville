"""FastAPI read-only observer API + static dashboard.

Never writes to the DB. Opened per-request via miniville.db.connect on the
resolved path so the dashboard follows MINIVILLE_DB / --db like the CLI.
"""
from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from fastapi import FastAPI, HTTPException, Query
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .. import db as dbmod
from .. import economy
from ..events import describe
from ..seasons import fmt_date, holiday_for, season_of
from ..timekeeper import TICKS_PER_DAY, day_of, fmt_tick

STATIC = Path(__file__).parent / "static"


def _rows(conn: sqlite3.Connection, sql: str, params: tuple = ()) -> list[dict]:
    return [dict(r) for r in conn.execute(sql, params).fetchall()]


# Map canvas is 1600x900; districts get fixed tiles so the geography reads the
# same for every spectator. Lake is up north, The Flats down south.
DISTRICT_TILES = {
    "Lakeshore":        (30,    20, 560, 300),
    "Greenhill":        (30,   340, 560, 300),
    "Downtown":         (620,  170, 430, 400),
    "Old Mill Quarter": (1070,  20, 500, 300),
    "The Flats":        (1070, 340, 500, 300),
}


def _district_layout() -> dict:
    zones = {name: {"name": name, "x": x, "y": y, "w": w, "h": h}
             for name, (x, y, w, h) in DISTRICT_TILES.items()}
    zones["_other"] = {"name": "Elsewhere", "x": 620, "y": 600, "w": 950, "h": 270}
    return zones


def _venue_xy(zone: dict, index: int) -> tuple[int, int]:
    """Grid layout inside the venue strip of a district tile (the bottom band
    is reserved for the homes block)."""
    cols = max(1, (zone["w"] - 20) // 110)
    col, row = index % cols, index // cols
    return (zone["x"] + 60 + col * 110, zone["y"] + 70 + row * 90)


def create_app(db_path: str | None = None) -> FastAPI:
    app = FastAPI(title="Miniville Observer", docs_url=None)

    def conn() -> sqlite3.Connection:
        return dbmod.connect(db_path)

    @app.get("/api/status")
    def status():
        c = conn()
        try:
            tick = int(dbmod.get_meta(c, "tick", "0") or 0)
            moods = {r["mood"]: r["c"] for r in c.execute(
                """SELECT s.mood, COUNT(*) c FROM agent_state s
                   JOIN agents a ON a.id=s.agent_id
                   WHERE a.alive=1 GROUP BY s.mood""")}
            pop = c.execute(
                "SELECT COUNT(*) n FROM agents WHERE alive=1").fetchone()["n"]
            day = day_of(tick)
            holiday = holiday_for(c, day)
            from .. import awards, baking, bandstand, birding, bookbindery, botany, ceramics, chapters, cinema, courts, cuisine, expansion, fermentation, festivals, ice_rink, kite_club, lanterns, marina, market, museum, music, observatory, postcards, potlucks, quilt, real_estate, regional, relief, repair_cafe, seed_library, stargazing, tabletop, transit, trivia_night, utilities, vinyl_swap, weather
            ms = museum.museum_summary(c)
            ts = transit.transit_summary(c, days=1)
            aws = awards.list_awards(c, limit=4)
            pks = potlucks.list_potlucks(c, limit=1)
            exps = expansion.list_expansions(c, limit=1)
            rg = regional.regional_summary(c, days=1)
            re_summ = real_estate.real_estate_summary(c)
            crt = courts.list_cases(c, limit=1)
            ch_summ = chapters.chapters_summary(c)
            ut = utilities.utilities_summary(c, days=1)
            sk = observatory.list_skywatch(c, limit=1)
            rc = cuisine.list_recipes(c, limit=1)
            mu = music.list_performances(c, limit=1)
            rl = relief.list_drives(c, limit=1)
            tb = tabletop.list_matches(c, limit=1)
            mr = marina.list_events(c, limit=1)
            bt = botany.list_events(c, limit=1)
            pc = postcards.list_postcards(c, limit=1)
            cr = ceramics.list_firings(c, limit=1)
            bd = birding.list_walks(c, limit=1)
            qt = quilt.list_bees(c, limit=1)
            cn = cinema.list_screenings(c, limit=1)
            fm = fermentation.list_batches(c, limit=1)
            ln = lanterns.list_vigils(c, limit=1)
            bk = baking.list_swaps(c, limit=1)
            bs = bandstand.list_concerts(c, limit=1)
            rc = repair_cafe.list_sessions(c, limit=1)
            bb = bookbindery.list_editions(c, limit=1)
            ir = ice_rink.list_sessions(c, limit=1)
            sl = seed_library.list_swaps(c, limit=1)
            kc = kite_club.list_meets(c, limit=1)
            vs = vinyl_swap.list_swaps(c, limit=1)
            sg = stargazing.list_nights(c, limit=1)
            tn = trivia_night.list_nights(c, limit=1)
            return {"tick": tick, "day": day + 1, "date": fmt_date(day),
                    "season": season_of(day),
                    "weather": weather.today(c, day),
                    "festival": festivals.active_festival(c, day),
                    "market": market.get_market_day(c, day),
                    "museum": {
                        "total_exhibits": ms["total_exhibits"],
                        "today_visitors": ms["today_visitors"],
                        "featured": ms["featured"],
                    },
                    "transit": ts["today"],
                    "awards": aws,
                    "potluck": pks[0] if pks else None,
                    "expansion": exps[0] if exps else None,
                    "regional": rg["today"],
                    "real_estate": {
                        "total_deeds": re_summ["total_deeds"],
                        "active_mortgages": re_summ["active_mortgages"],
                        "max_generation": re_summ["max_generation"],
                    },
                    "courts": crt[0] if crt else None,
                    "chapters": {
                        "active_count": ch_summ["active_count"],
                        "completed_count": ch_summ["completed_count"],
                    },
                    "utilities": ut["today"],
                    "observatory": sk[0] if sk else None,
                    "cuisine": rc[0] if rc else None,
                    "music": mu[0] if mu else None,
                    "relief": rl[0] if rl else None,
                    "tabletop": tb[0] if tb else None,
                    "marina": mr[0] if mr else None,
                    "botany": bt[0] if bt else None,
                    "postcards": pc[0] if pc else None,
                    "ceramics": cr[0] if cr else None,
                    "birding": bd[0] if bd else None,
                    "quilt": qt[0] if qt else None,
                    "cinema": cn[0] if cn else None,
                    "fermentation": fm[0] if fm else None,
                    "lanterns": ln[0] if ln else None,
                    "baking": bk[0] if bk else None,
                    "bandstand": bs[0] if bs else None,
                    "repair_cafe": rc[0] if rc else None,
                    "bookbindery": bb[0] if bb else None,
                    "ice_rink": ir[0] if ir else None,
                    "seed_library": sl[0] if sl else None,
                    "kite_club": kc[0] if kc else None,
                    "vinyl_swap": vs[0] if vs else None,
                    "stargazing": sg[0] if sg else None,
                    "trivia_night": tn[0] if tn else None,
                    "holiday": holiday.name if holiday else None,
                    "time": fmt_tick(tick), "population": pop, "moods": moods}
        finally:
            c.close()

    @app.get("/api/economy")
    def economy_view(days: int = Query(30, le=400)):
        c = conn()
        try:
            stats = economy.economy_stats(c)
            businesses = _rows(c,
                """SELECT p.name, p.kind, p.district, b.status, b.balance_cents,
                          b.revenue_total, b.payroll_total, b.price_index,
                          b.ema_traffic, b.closed_tick, b.owner_id,
                          o.name owner_name, b.founded_tick, b.concept,
                          b.draws_total
                   FROM businesses b JOIN places p ON p.id=b.place_id
                   LEFT JOIN agents o ON o.id=b.owner_id
                   ORDER BY b.balance_cents DESC""")
            series = _rows(c,
                """SELECT * FROM economy_days WHERE money_supply_cents > 0
                   ORDER BY day DESC LIMIT ?""", (days,))
            series.reverse()
            from ..housing import district_profile
            return {"stats": stats, "businesses": businesses, "series": series,
                    "districts": district_profile(c)}
        finally:
            c.close()

    @app.get("/api/venues")
    def venues():
        c = conn()
        try:
            occ = {r["place_id"]: r["n"] for r in c.execute(
                """SELECT place_id, COUNT(*) n FROM agent_state
                   WHERE place_id IS NOT NULL GROUP BY place_id""")}
            out = []
            for p in c.execute(
                    "SELECT id,name,kind,district,capacity FROM places ORDER BY kind,name"):
                out.append({**dict(p), "occupancy": occ.get(p["id"], 0)})
            return out
        finally:
            c.close()

    @app.get("/api/feed")
    def feed(day: int | None = Query(None), limit: int = Query(50, le=200)):
        c = conn()
        try:
            tick = int(dbmod.get_meta(c, "tick", "0") or 0)
            d = day - 1 if day else day_of(tick)
            rows = _rows(c,
                "SELECT * FROM events WHERE day=? ORDER BY importance DESC, id DESC LIMIT ?",
                (d, limit))
            # identical rendered lines (e.g. a pre-guard duplicate cohabitation)
            # merge into one row with a xN badge rather than repeating verbatim
            counts = {}
            for e in rows:
                e["text"] = describe(c, e)
                e["tick_of_day"] = e["tick"] % TICKS_PER_DAY
                counts[e["text"]] = counts.get(e["text"], 0) + 1
            merged, seen = [], set()
            for e in rows:
                if e["text"] in seen:
                    continue
                seen.add(e["text"])
                if counts[e["text"]] > 1:
                    e["text"] += f" (x{counts[e['text']]})"
                merged.append(e)
            return merged
        finally:
            c.close()

    @app.get("/api/residents")
    def residents(q: str = "", limit: int = Query(40, le=200)):
        c = conn()
        try:
            return _rows(c,
                """SELECT a.id, a.name, a.age, a.sex, a.occupation,
                          a.marital_status, a.avatar_path,
                          s.mood, s.activity, p.name place
                   FROM agents a
                   LEFT JOIN agent_state s ON s.agent_id=a.id
                   LEFT JOIN places p ON p.id=s.place_id
                   WHERE a.alive=1 AND a.name LIKE ?
                   ORDER BY a.name LIMIT ?""",
                (f"%{q}%", limit))
        finally:
            c.close()

    @app.get("/api/resident/{agent_id}")
    def resident(agent_id: int):
        c = conn()
        try:
            a = c.execute("SELECT * FROM agents WHERE id=?", (agent_id,)).fetchone()
            if not a:
                raise HTTPException(404, "no such resident")
            st = c.execute(
                "SELECT * FROM agent_state WHERE agent_id=?", (agent_id,)).fetchone()
            rels = _rows(c,
                """SELECT r.label, r.familiarity, r.affinity, r.romance,
                          x.id, x.name
                   FROM relationships r
                   JOIN agents x ON x.id=(CASE WHEN r.a_id=? THEN r.b_id ELSE r.a_id END)
                   WHERE r.a_id=? OR r.b_id=?
                   ORDER BY r.familiarity DESC LIMIT 15""",
                (agent_id, agent_id, agent_id))
            recent = _rows(c,
                "SELECT * FROM events WHERE a_id=? OR b_id=? ORDER BY id DESC LIMIT 10",
                (agent_id, agent_id))
            for e in recent:
                e["text"] = describe(c, e)
            job = c.execute(
                """SELECT j.role, p.name place FROM jobs j
                   JOIN places p ON p.id=j.place_id WHERE j.agent_id=?""",
                (agent_id,)).fetchone()
            owed_by = _rows(c,
                """SELECT x.name creditor, d.kind FROM debts d
                   JOIN agents x ON x.id=d.creditor_id
                   WHERE d.debtor_id=? AND d.repaid_tick IS NULL""", (agent_id,))
            owed_to = _rows(c,
                """SELECT x.name debtor, d.kind FROM debts d
                   JOIN agents x ON x.id=d.debtor_id
                   WHERE d.creditor_id=? AND d.repaid_tick IS NULL""", (agent_id,))
            from ..memory import retrieve
            mems = [{"day": m["day"] + 1, "kind": m["kind"], "text": m["text"],
                     "importance": m["importance"]}
                    for m in retrieve(c, agent_id, k=8)]
            from ..groups import memberships_of
            from ..conflict import influence_of
            from ..enterprise import owned_by
            from ..genealogy import family_tree
            from ..individual import resident_summary
            a = dict(a)
            a["influence"] = influence_of(c, agent_id)
            return {"agent": a, "state": dict(st) if st else {},
                    "job": dict(job) if job else None,
                    "debts": {"owes": owed_by, "owed": owed_to},
                    "relationships": rels, "recent": recent, "memories": mems,
                    "groups": memberships_of(c, agent_id),
                    "owns": [dict(b) for b in owned_by(c, agent_id)],
                    "individual": resident_summary(c, agent_id),
                    "chapters": __import__("miniville.chapters", fromlist=["chapters_of"]).chapters_of(c, agent_id),
                    "family": family_tree(c, agent_id)}
        finally:
            c.close()

    @app.get("/api/ambitions")
    def ambitions_view(status: str = "active", limit: int = Query(50, le=200)):
        c = conn()
        try:
            from ..ambitions import list_ambitions
            return list_ambitions(c, status=status, limit=limit)
        finally:
            c.close()

    @app.get("/api/individual")
    def individual_view():
        c = conn()
        try:
            from ..individual import town_individualism_stats
            return town_individualism_stats(c)
        finally:
            c.close()

    @app.get("/api/mentorships")
    def mentorships_view(status: str = "all", limit: int = Query(50, le=200)):
        c = conn()
        try:
            from ..mentorship import list_mentorships, tradition_stats
            return {
                "mentorships": list_mentorships(c, status=status, limit=limit),
                "traditions": tradition_stats(c),
            }
        finally:
            c.close()

    @app.get("/api/keepsakes")
    def keepsakes_view(heirlooms_only: bool = False, limit: int = Query(40, le=200)):
        c = conn()
        try:
            from ..keepsakes import list_keepsakes
            return list_keepsakes(c, heirlooms_only=heirlooms_only, limit=limit)
        finally:
            c.close()

    @app.get("/api/neighborhoods")
    def neighborhoods_view():
        c = conn()
        try:
            from ..neighborhood import neighborhood_stats
            return neighborhood_stats(c)
        finally:
            c.close()

    @app.get("/api/milestones")
    def milestones_view(limit: int = Query(40, le=200)):
        c = conn()
        try:
            from ..milestones import list_milestones
            return list_milestones(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/culture")
    def culture_view(limit: int = Query(40, le=200)):
        c = conn()
        try:
            from ..culture import list_cultural_commons
            return list_cultural_commons(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/diary")
    def diary_view(agent_id: int | None = None, limit: int = Query(30, le=200)):
        c = conn()
        try:
            from ..correspondence import diary_of, list_diaries
            if agent_id is not None:
                return diary_of(c, agent_id, limit=limit)
            return list_diaries(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/competitions")
    def competitions_view(limit: int = Query(30, le=200)):
        c = conn()
        try:
            from ..competitions import list_competitions
            return list_competitions(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/projects")
    def projects_view():
        c = conn()
        try:
            from ..civic_projects import list_projects
            return list_projects(c)
        finally:
            c.close()

    @app.get("/api/health")
    def health_view():
        c = conn()
        try:
            from ..health import health_stats
            return health_stats(c)
        finally:
            c.close()

    @app.get("/api/network")
    def network_view(filter_kind: str = "all", limit_edges: int = Query(200, le=400)):
        """Town-wide social network graph: district-clustered nodes and
        strongest non-stranger + mentorship edges."""
        c = conn()
        try:
            rel_edges = _rows(c,
                """SELECT r.a_id, r.b_id, r.label, r.affinity, r.familiarity, r.romance
                   FROM relationships r
                   JOIN agents a ON a.id = r.a_id
                   JOIN agents b ON b.id = r.b_id
                   WHERE a.alive = 1 AND b.alive = 1 AND r.label != 'stranger'
                   ORDER BY ABS(r.affinity) + r.familiarity DESC
                   LIMIT ?""", (limit_edges * 2,))
            ment_edges = _rows(c,
                """SELECT m.mentor_id AS a_id, m.apprentice_id AS b_id,
                          'mentorship' AS label, 45.0 AS affinity, 55.0 AS familiarity,
                          0.0 AS romance, m.craft, m.status
                   FROM mentorships m
                   JOIN agents a ON a.id = m.mentor_id
                   JOIN agents b ON b.id = m.apprentice_id
                   WHERE a.alive = 1 AND b.alive = 1""")
            all_edges = ment_edges + rel_edges
            if filter_kind == "romance":
                all_edges = [e for e in all_edges if e["label"] in ("spouse", "partner", "sweetheart", "kin")]
            elif filter_kind == "mentorship":
                all_edges = [e for e in all_edges if e["label"] == "mentorship"]
            elif filter_kind == "rivalry":
                all_edges = [e for e in all_edges if e["label"] in ("rival", "estranged") or (e.get("affinity") or 0) <= -15]

            all_edges = all_edges[:limit_edges]
            node_ids = sorted({int(e["a_id"]) for e in all_edges} | {int(e["b_id"]) for e in all_edges})
            if not node_ids:
                top_agents = _rows(c,
                    """SELECT a.id, a.name, a.sex, COALESCE(a.standing, 0) AS standing,
                              COALESCE(p.district, 'Downtown') AS district
                       FROM agents a
                       LEFT JOIN places p ON p.id = a.home_place_id
                       WHERE a.alive = 1 ORDER BY a.id LIMIT 60""")
                return {"nodes": top_agents, "edges": []}

            ph = ",".join("?" * len(node_ids))
            nodes = _rows(c,
                f"""SELECT a.id, a.name, a.sex, a.occupation,
                           COALESCE(a.standing, 0) AS standing,
                           COALESCE(p.district, 'Downtown') AS district
                    FROM agents a
                    LEFT JOIN places p ON p.id = a.home_place_id
                    WHERE a.id IN ({ph})
                    ORDER BY a.id""", tuple(node_ids))
            deg: dict[int, int] = {}
            for e in all_edges:
                deg[int(e["a_id"])] = deg.get(int(e["a_id"]), 0) + 1
                deg[int(e["b_id"])] = deg.get(int(e["b_id"]), 0) + 1
            for n in nodes:
                n["degree"] = deg.get(int(n["id"]), 0)
            return {"nodes": nodes, "edges": all_edges}
        finally:
            c.close()

    @app.get("/api/memories/{agent_id}")
    def memories(agent_id: int, k: int = Query(10, le=50)):
        c = conn()
        try:
            from ..memory import retrieve
            return [{"day": m["day"] + 1, "tick": m["tick"], "kind": m["kind"],
                     "text": m["text"], "importance": m["importance"]}
                    for m in retrieve(c, agent_id, k=k)]
        finally:
            c.close()

    @app.get("/api/newspaper")
    def newspaper(week: int | None = Query(None)):
        """The Gazette's account, plus the neutral event ledger beside it."""
        from ..events import describe
        from ..newspaper import observer_record
        c = conn()

        def edition(row):
            data = dict(row)
            data["week"] += 1
            publisher = c.execute("SELECT name FROM agents WHERE id=?",
                                  (data.get("publisher_id"),)).fetchone()
            editor = c.execute("SELECT name FROM agents WHERE id=?",
                               (data.get("editor_id"),)).fetchone()
            data["publisher"] = publisher["name"] if publisher else "Gazette staff"
            data["editor"] = editor["name"] if editor else "Gazette staff"
            data["editorial_basis"] = data.get("editorial_basis") or "independent local paper"
            data["credibility"] = float(data.get("credibility") or 1.0)
            try:
                stored_claims = json.loads(data.get("claims_json") or "[]")
            except (TypeError, ValueError):
                stored_claims = []
            claims = []
            for claim in stored_claims:
                event = c.execute("SELECT * FROM events WHERE id=?",
                                  (claim.get("event_id"),)).fetchone()
                claims.append({**claim, "observer_record": describe(c, event) if event else None,
                               "verdict": "conflicts with the event ledger"
                               if claim.get("truth") is False else "unverified"})
            data["claims"] = claims
            data["observer_record"] = observer_record(c, data["week"] - 1)
            data["source_note"] = (
                "The Gazette is written by residents and has an editorial line. "
                "The Observer Record below is the simulation's event ledger.")
            return data

        try:
            if week is not None:
                row = c.execute("SELECT * FROM newspapers WHERE week=?",
                                (week - 1,)).fetchone()
                if not row:
                    raise HTTPException(404, "no edition for that week")
                return edition(row)
            rows = _rows(c, "SELECT week, created_tick, publisher_id, editor_id, "
                        "editorial_line, editorial_basis, credibility, readers "
                        "FROM newspapers ORDER BY week DESC LIMIT 20")
            for r in rows:
                r["week"] += 1
                for field in ("publisher_id", "editor_id"):
                    if r[field]:
                        person = c.execute("SELECT name FROM agents WHERE id=?",
                                            (r[field],)).fetchone()
                        r[field.replace("_id", "")] = person["name"] if person else None
            latest = c.execute("SELECT * FROM newspapers ORDER BY week DESC "
                               "LIMIT 1").fetchone()
            return {"editions": rows, "latest": edition(latest) if latest else None}
        finally:
            c.close()

    @app.get("/api/chronicle/{day}")
    def chronicle(day: int):
        c = conn()
        try:
            row = c.execute(
                "SELECT text FROM chronicle WHERE day=?", (day - 1,)).fetchone()
            narrs = _rows(c,
                "SELECT source, text FROM narratives WHERE day=?", (day - 1,))
            if not row and not narrs:
                raise HTTPException(404, "nothing written for that day")
            return {"day": day, "chronicle": row["text"] if row else None,
                    "narratives": narrs}
        finally:
            c.close()

    @app.get("/api/debts")
    def debts(open_only: bool = True, limit: int = Query(100, le=500)):
        c = conn()
        try:
            q = """SELECT d.id, d.kind, d.created_tick, d.repaid_tick,
                          x.name debtor, y.name creditor
                   FROM debts d JOIN agents x ON x.id=d.debtor_id
                   JOIN agents y ON y.id=creditor_id"""
            if open_only:
                q += " WHERE d.repaid_tick IS NULL"
            q += " ORDER BY d.created_tick DESC LIMIT ?"
            return _rows(c, q, (limit,))
        finally:
            c.close()

    @app.get("/api/map")
    def map_view():
        """Town map: district tiles, venue positions (deterministic per id),
        and every resident's current place + activity."""
        c = conn()
        try:
            districts = _district_layout()
            places = _rows(c, """
                SELECT p.id, p.name, p.kind, p.district, p.capacity,
                       p.open_tick, p.close_tick,
                       COALESCE(b.status,'open') AS bstatus
                FROM places p
                LEFT JOIN businesses b ON b.place_id=p.id
                WHERE p.kind != 'home'""")
            agents = _rows(c, """
                SELECT s.agent_id id, s.place_id place, s.activity, s.mood,
                       a.name, a.sex, hp.district AS hdist
                FROM agent_state s JOIN agents a ON a.id=s.agent_id
                LEFT JOIN places hp ON hp.id=a.home_place_id
                WHERE a.alive=1""")
            by_district = {}
            for p in places:
                by_district.setdefault(p["district"], []).append(p)
            for district, plist in by_district.items():
                zone = districts.get(district, districts["_other"])
                for i, p in enumerate(sorted(plist, key=lambda q: q["id"])):
                    p["x"], p["y"] = _venue_xy(zone, i)
                    p["closed"] = p["bstatus"] == "closed"
            home_counts = {name: c.execute(
                "SELECT COUNT(*) n FROM places WHERE kind='home' AND district=?",
                (name,)).fetchone()["n"] for name in DISTRICT_TILES}
            from ..housing import district_profile
            from .. import festivals, music, observatory, transit, utilities, weather
            profile = {d["district"]: d for d in district_profile(c)}
            tick = int(dbmod.get_meta(c, "tick", "0") or 0)
            cur_day = day_of(tick)
            try:
                exp_rows = c.execute(
                    "SELECT place_id FROM town_expansions "
                    "WHERE kind = 'new_landmark' AND place_id IS NOT NULL"
                ).fetchall()
                exp_place_ids = [int(r["place_id"]) for r in exp_rows]
            except Exception:
                exp_place_ids = []
            sk_rows = observatory.list_skywatch(c, limit=1)
            mu_rows = music.list_performances(c, limit=1)
            return {
                "districts": [dict(z, homes=home_counts.get(z["name"], 0),
                                   profile=profile.get(z["name"]))
                              for z in districts.values()],
                "places": places,
                "agents": agents,
                "weather": weather.today(c, cur_day),
                "festival": festivals.active_festival(c, cur_day),
                "transit": transit.transit_summary(c, days=1)["today"],
                "utilities": utilities.utilities_summary(c, days=1)["today"],
                "expansion_place_ids": exp_place_ids,
                "skywatch": sk_rows[0] if sk_rows else None,
                "music": mu_rows[0] if mu_rows else None,
            }
        finally:
            c.close()

    @app.get("/api/graph/{agent_id}")
    def graph(agent_id: int):
        """Ego relationship network: the resident, their partners (ring 1) and
        their partners' partners (ring 2). The client lays it out radially.
        Bounded to ~120 nodes / 160 edges so it stays readable."""
        c = conn()
        try:
            ego = c.execute(
                "SELECT id, name, sex FROM agents WHERE id=?",
                (agent_id,)).fetchone()
            if not ego:
                return {"error": "no such agent"}
            rels = _rows(c, """
                SELECT a_id, b_id, label, affinity, familiarity, romance
                FROM relationships
                WHERE a_id=? OR b_id=?""", (agent_id, agent_id))
            ring1 = sorted({(r["b_id"] if r["a_id"] == agent_id else r["a_id"])
                            for r in rels})
            # second ring: partners of partners, strongest first, capped
            ring2_raw = {}
            if ring1:
                ph = ",".join("?" * len(ring1))
                rows = c.execute(
                    f"""SELECT a_id, b_id, label, affinity, familiarity
                        FROM relationships
                        WHERE (a_id IN ({ph}) OR b_id IN ({ph}))
                          AND a_id != ? AND b_id != ?""",
                    (*ring1, *ring1, agent_id, agent_id)).fetchall()
                for r in rows:
                    for end in (r["a_id"], r["b_id"]):
                        if end != agent_id and end not in ring1:
                            ring2_raw[end] = max(
                                ring2_raw.get(end, 0), r["familiarity"])
                ring2_edges = [r for r in rows
                               if r["a_id"] in ring1 or r["b_id"] in ring1]
            else:
                ring2_edges = []
            ring2 = [k for k, _ in sorted(
                ring2_raw.items(), key=lambda kv: -kv[1])][:100]
            ids = [agent_id] + ring1 + ring2
            ph = ",".join("?" * len(ids))
            names = {r["id"]: r for r in c.execute(
                f"SELECT id, name, sex FROM agents WHERE id IN ({ph})", ids)}
            node_set = set(ids)
            edges = rels + ring2_edges
            # cap edges by familiarity for readability
            edges = [e for e in edges
                     if e["a_id"] in node_set and e["b_id"] in node_set]
            edges.sort(key=lambda e: -e["familiarity"])
            edges = edges[:160]
            nodes = ([{"id": agent_id, "name": ego["name"],
                       "sex": ego["sex"], "ring": 0}]
                     + [{"id": i, "name": names[i]["name"],
                         "sex": names[i]["sex"], "ring": 1}
                        for i in ring1 if i in names]
                     + [{"id": i, "name": names[i]["name"],
                         "sex": names[i]["sex"], "ring": 2}
                        for i in ring2 if i in names])
            return {"ego": dict(ego), "nodes": nodes, "edges": edges}
        finally:
            c.close()

    @app.get("/api/groups")
    def groups_view():
        """The town's affiliations, with their rosters."""
        from ..groups import roster
        c = conn()
        try:
            return {"groups": roster(c)}
        finally:
            c.close()

    @app.get("/api/council")
    def council_view():
        """Who governs, what they last decided, and what they have changed."""
        from ..conflict import most_influential
        from ..politics import POLICIES, council, next_election_day, policy
        from .. import press
        c = conn()
        try:
            boycotts = _rows(c, """SELECT b.*, g.name group_name, p.name place_name
                                   FROM boycotts b
                                   JOIN groups g ON g.id=b.group_id
                                   JOIN places p ON p.id=b.place_id
                                   ORDER BY b.started_day DESC""")
            elections = _rows(c, "SELECT * FROM elections ORDER BY id DESC LIMIT 5")
            latest_endorsements: dict = {}
            for el in elections:
                raw_e = el.get("endorsements_json") or "{}"
                try:
                    parsed_e = json.loads(raw_e)
                except ValueError:
                    parsed_e = {}
                el["endorsements"] = parsed_e
                if not latest_endorsements and isinstance(parsed_e, dict):
                    latest_endorsements = parsed_e
            profile = c.execute("SELECT * FROM newspaper_profile WHERE id=1").fetchone()
            return {
                "seats": council(c),
                "policies": {name: {"now": policy(c, name), "default": POLICIES[name][0],
                                    "low": POLICIES[name][1], "high": POLICIES[name][2]}
                             for name in sorted(POLICIES)},
                "opinion": press.all_opinion(c),
                "press": {
                    "readers": press.readers(c),
                    "adults": press.eligible_adults(c),
                    "reach": round(press.reach(c), 4),
                    "credibility": round(press.credibility(c), 4),
                    "editorial_line": profile["editorial_line"] if profile else None,
                    "endorsements": latest_endorsements,
                },
                "endorsements": latest_endorsements,
                "next_election_day": next_election_day(c),
                "motions": _rows(c, "SELECT * FROM motions ORDER BY id DESC LIMIT 20"),
                "boycotts": boycotts,
                "elections": elections,
                "influential": most_influential(c, 8),
            }
        finally:
            c.close()

    @app.get("/api/shocks")
    def shocks_view():
        c = conn()
        try:
            from .. import shocks
            return shocks.list_shocks(c)
        finally:
            c.close()

    @app.get("/api/relationships")
    def relationships(label: str = "", limit: int = Query(100, le=500)):
        c = conn()
        try:
            return _rows(c,
                """SELECT r.label, r.familiarity, r.affinity, r.romance,
                          x.name a_name, y.name b_name, r.a_id, r.b_id
                   FROM relationships r
                   JOIN agents x ON x.id=r.a_id JOIN agents y ON y.id=r.b_id
                   WHERE r.label LIKE ? AND r.label != 'stranger'
                   ORDER BY r.familiarity DESC LIMIT ?""",
                (f"{label}%", limit))
        finally:
            c.close()

    import threading
    _step_lock = threading.Lock()

    @app.get("/api/pets")
    def pets_view():
        c = conn()
        try:
            from .. import pets
            return pets.pet_summary(c)
        finally:
            c.close()

    @app.get("/api/flea-market")
    def flea_market_view():
        c = conn()
        try:
            from .. import flea_market
            return flea_market.market_summary(c)
        finally:
            c.close()

    @app.get("/api/youth")
    def youth_view():
        c = conn()
        try:
            from .. import youth
            return youth.youth_summary(c)
        finally:
            c.close()

    @app.get("/api/history")
    def history_view():
        c = conn()
        try:
            from .. import history
            return history.history_summary(c)
        finally:
            c.close()

    @app.get("/api/radio")
    def radio_view():
        c = conn()
        try:
            from .. import radio
            return radio.radio_summary(c)
        finally:
            c.close()

    @app.get("/api/guilds")
    def guilds_view():
        c = conn()
        try:
            from .. import guilds
            return guilds.guilds_summary(c)
        finally:
            c.close()

    @app.get("/api/harvest")
    def harvest_view():
        c = conn()
        try:
            from .. import harvest
            return harvest.harvest_summary(c)
        finally:
            c.close()

    @app.get("/api/sports")
    def sports_view():
        c = conn()
        try:
            from .. import sports
            return sports.sports_summary(c)
        finally:
            c.close()

    @app.get("/api/brigade")
    def brigade_view():
        c = conn()
        try:
            from .. import fire_brigade
            return fire_brigade.brigade_summary(c)
        finally:
            c.close()

    @app.get("/api/bookclub")
    def bookclub_view():
        c = conn()
        try:
            from .. import book_club
            return book_club.book_club_summary(c)
        finally:
            c.close()

    @app.get("/api/renovations")
    def renovations_view():
        c = conn()
        try:
            from .. import renovations
            return renovations.renovations_summary(c)
        finally:
            c.close()

    @app.get("/api/jubilee")
    def jubilee_view():
        c = conn()
        try:
            from .. import jubilee
            return jubilee.jubilee_summary(c)
        finally:
            c.close()

    @app.get("/api/theater")
    def theater_view():
        c = conn()
        try:
            from .. import theater
            return theater.theater_summary(c)
        finally:
            c.close()

    @app.get("/api/commons")
    def commons_view():
        c = conn()
        try:
            from .. import commons_library
            return commons_library.commons_library_summary(c)
        finally:
            c.close()

    @app.get("/api/plaques")
    def plaques_view():
        c = conn()
        try:
            from .. import plaques
            return plaques.plaques_summary(c)
        finally:
            c.close()

    @app.get("/api/sabbaticals")
    def sabbaticals_view():
        c = conn()
        try:
            from .. import sabbaticals
            return sabbaticals.sabbaticals_summary(c)
        finally:
            c.close()

    @app.get("/api/weather")
    def weather_view():
        c = conn()
        try:
            from .. import weather
            return weather.summary(c)
        finally:
            c.close()

    @app.get("/api/festivals")
    def festivals_view(limit: int = Query(12, le=50)):
        c = conn()
        try:
            from .. import festivals
            tick = int(dbmod.get_meta(c, "tick", "0") or 0)
            return {
                "active": festivals.active_festival(c, day_of(tick)),
                "festivals": festivals.list_festivals(c, limit=limit),
            }
        finally:
            c.close()

    @app.get("/api/museum")
    def museum_view(limit: int = Query(24, le=100)):
        c = conn()
        try:
            from .. import museum
            summ = museum.museum_summary(c)
            if limit != 12:
                summ["exhibits"] = museum.list_exhibits(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/market")
    def market_view(days: int = Query(14, le=90)):
        c = conn()
        try:
            from .. import market
            tick = int(dbmod.get_meta(c, "tick", "0") or 0)
            return {
                "today": market.get_market_day(c, day_of(tick)),
                "history": market.market_history(c, days=days),
            }
        finally:
            c.close()

    @app.get("/api/transit")
    def transit_view(days: int = Query(14, le=90)):
        c = conn()
        try:
            from .. import transit
            return transit.transit_summary(c, days=days)
        finally:
            c.close()

    @app.get("/api/awards")
    def awards_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import awards
            summ = awards.awards_summary(c)
            if limit != 20:
                summ["awards"] = awards.list_awards(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/potlucks")
    def potlucks_view(limit: int = Query(16, le=100)):
        c = conn()
        try:
            from .. import potlucks
            summ = potlucks.potlucks_summary(c)
            if limit != 16:
                summ["potlucks"] = potlucks.list_potlucks(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/expansion")
    def expansion_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import expansion
            summ = expansion.expansion_summary(c)
            if limit != 20:
                summ["expansions"] = expansion.list_expansions(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/regional")
    def regional_view(days: int = Query(14, le=90)):
        c = conn()
        try:
            from .. import regional
            return regional.regional_summary(c, days=days)
        finally:
            c.close()

    @app.get("/api/deeds")
    def deeds_view(limit: int = Query(25, le=100)):
        c = conn()
        try:
            from .. import real_estate
            summ = real_estate.real_estate_summary(c)
            if limit != 25:
                summ["deeds"] = real_estate.list_deeds(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/courts")
    def courts_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import courts
            summ = courts.courts_summary(c)
            if limit != 20:
                summ["cases"] = courts.list_cases(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/chapters")
    def chapters_view(status: str = "all", limit: int = Query(24, le=100)):
        c = conn()
        try:
            from .. import chapters
            summ = chapters.chapters_summary(c)
            if status != "all" or limit != 24:
                summ["chapters"] = chapters.list_chapters(c, status=status, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/utilities")
    def utilities_view(days: int = Query(14, le=90)):
        c = conn()
        try:
            from .. import utilities
            return utilities.utilities_summary(c, days=days)
        finally:
            c.close()

    @app.get("/api/observatory")
    def observatory_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import observatory
            summ = observatory.observatory_summary(c)
            if limit != 20:
                summ["events"] = observatory.list_skywatch(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/cuisine")
    def cuisine_view(limit: int = Query(24, le=100)):
        c = conn()
        try:
            from .. import cuisine
            summ = cuisine.cuisine_summary(c)
            if limit != 24:
                summ["recipes"] = cuisine.list_recipes(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/music")
    def music_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import music
            summ = music.music_summary(c)
            if limit != 20:
                summ["performances"] = music.list_performances(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/relief")
    def relief_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import relief
            summ = relief.relief_summary(c)
            if limit != 20:
                summ["drives"] = relief.list_drives(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/tabletop")
    def tabletop_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import tabletop
            summ = tabletop.tabletop_summary(c)
            if limit != 20:
                summ["matches"] = tabletop.list_matches(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/marina")
    def marina_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import marina
            summ = marina.marina_summary(c)
            if limit != 20:
                summ["events"] = marina.list_events(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/botany")
    def botany_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import botany
            summ = botany.botany_summary(c)
            if limit != 20:
                summ["events"] = botany.list_events(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/postcards")
    def postcards_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import postcards
            summ = postcards.postcards_summary(c)
            if limit != 20:
                summ["postcards"] = postcards.list_postcards(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/ceramics")
    def ceramics_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import ceramics
            summ = ceramics.ceramics_summary(c)
            if limit != 20:
                summ["firings"] = ceramics.list_firings(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/birding")
    def birding_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import birding
            summ = birding.birding_summary(c)
            if limit != 20:
                summ["walks"] = birding.list_walks(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/quilt")
    def quilt_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import quilt
            summ = quilt.quilt_summary(c)
            if limit != 20:
                summ["bees"] = quilt.list_bees(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/cinema")
    def cinema_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import cinema
            summ = cinema.cinema_summary(c)
            if limit != 20:
                summ["screenings"] = cinema.list_screenings(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/fermentation")
    def fermentation_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import fermentation
            summ = fermentation.fermentation_summary(c)
            if limit != 20:
                summ["batches"] = fermentation.list_batches(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/lanterns")
    def lanterns_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import lanterns
            summ = lanterns.lanterns_summary(c)
            if limit != 20:
                summ["vigils"] = lanterns.list_vigils(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/baking")
    def baking_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import baking
            summ = baking.baking_summary(c)
            if limit != 20:
                summ["swaps"] = baking.list_swaps(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/bandstand")
    def bandstand_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import bandstand
            summ = bandstand.bandstand_summary(c)
            if limit != 20:
                summ["concerts"] = bandstand.list_concerts(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/repair-cafe")
    def repair_cafe_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import repair_cafe
            summ = repair_cafe.repair_cafe_summary(c)
            if limit != 20:
                summ["sessions"] = repair_cafe.list_sessions(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/bookbindery")
    def bookbindery_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import bookbindery
            summ = bookbindery.bookbindery_summary(c)
            if limit != 20:
                summ["editions"] = bookbindery.list_editions(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/ice-rink")
    def ice_rink_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import ice_rink
            summ = ice_rink.ice_rink_summary(c)
            if limit != 20:
                summ["sessions"] = ice_rink.list_sessions(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/seed-library")
    def seed_library_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import seed_library
            summ = seed_library.seed_library_summary(c)
            if limit != 20:
                summ["swaps"] = seed_library.list_swaps(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/kite-club")
    def kite_club_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import kite_club
            summ = kite_club.kite_club_summary(c)
            if limit != 20:
                summ["meets"] = kite_club.list_meets(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/vinyl-swap")
    def vinyl_swap_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import vinyl_swap
            summ = vinyl_swap.vinyl_swap_summary(c)
            if limit != 20:
                summ["swaps"] = vinyl_swap.list_swaps(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/stargazing")
    def stargazing_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import stargazing
            summ = stargazing.stargazing_summary(c)
            if limit != 20:
                summ["nights"] = stargazing.list_nights(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/trivia-night")
    def trivia_night_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import trivia_night
            summ = trivia_night.trivia_night_summary(c)
            if limit != 20:
                summ["nights"] = trivia_night.list_nights(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/social-graph")
    def social_graph_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import social_graph
            summ = social_graph.social_graph_summary(c)
            if limit != 15:
                summ["recent"] = social_graph.list_introductions(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/trust")
    def trust_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import trust_ledger
            summ = trust_ledger.trust_summary(c)
            summ["top_bonds"] = trust_ledger.list_top_bonds(c, limit=limit)
            summ["active_grudge_list"] = trust_ledger.list_active_grudges(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/coalitions")
    def coalitions_view(limit: int = Query(12, le=50)):
        c = conn()
        try:
            from .. import coalitions
            summ = coalitions.coalitions_summary(c)
            summ["cliques"] = coalitions.list_cliques(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/gossip")
    def gossip_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import gossip
            summ = gossip.gossip_summary(c)
            if limit != 15:
                summ["recent"] = gossip.list_gossip(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/reconciliation")
    def reconciliation_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import reconciliation
            summ = reconciliation.reconciliation_summary(c)
            if limit != 15:
                summ["recent"] = reconciliation.list_truces(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/household-alliances")
    def household_alliances_view(limit: int = Query(12, le=50)):
        c = conn()
        try:
            from .. import household_ties
            summ = household_ties.household_cohesion_summary(c)
            summ["alliances"] = household_ties.list_alliances(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/mutual-aid")
    def mutual_aid_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import neighbor_aid
            summ = neighbor_aid.mutual_aid_summary(c)
            if limit != 15:
                summ["recent"] = neighbor_aid.list_mutual_aid(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/relations/storylines")
    def relation_storylines_view():
        c = conn()
        try:
            from .. import relation_alerts
            return relation_alerts.relation_storylines(c)
        finally:
            c.close()

    @app.get("/api/clique-rivalries")
    def clique_rivalries_view(limit: int = Query(10, le=50)):
        c = conn()
        try:
            from .. import clique_rivalry
            summ = clique_rivalry.clique_rivalry_summary(c)
            summ["rivalries"] = clique_rivalry.list_clique_rivalries(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/relations/agent/{agent_id}")
    def relation_dossier_view(agent_id: int, limit: int = Query(5, le=20)):
        c = conn()
        try:
            from .. import trust_profile
            dos = trust_profile.resident_dossier(c, agent_id, limit=limit)
            if dos is None:
                from fastapi import HTTPException
                raise HTTPException(status_code=404, detail="Agent not found")
            return dos
        finally:
            c.close()

    @app.get("/api/relations/health")
    def relation_health_view():
        c = conn()
        try:
            from .. import relation_health
            return relation_health.social_health_metrics(c)
        finally:
            c.close()

    @app.get("/api/relations/history")
    def relation_history_view(limit: int = Query(30, le=365)):
        c = conn()
        try:
            from .. import trust_history
            return trust_history.history_summary(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/export")
    def relation_export_view(limit: int = Query(20, le=50)):
        c = conn()
        try:
            from .. import relation_export
            return relation_export.build_relation_snapshot(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/pillars")
    def social_pillars_view(limit: int = Query(10, le=25)):
        c = conn()
        try:
            from .. import social_influence
            return {"pillars": social_influence.top_social_pillars(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/clique-gatherings")
    def clique_gatherings_view(limit: int = Query(10, le=50)):
        c = conn()
        try:
            from .. import clique_events
            summ = clique_events.clique_gatherings_summary(c)
            summ["recent"] = clique_events.list_clique_gatherings(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/household-gifts")
    def household_gifts_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import household_gifts
            summ = household_gifts.household_gifts_summary(c)
            summ["recent"] = household_gifts.list_household_gifts(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/household-solidarity")
    def household_solidarity_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import household_solidarity
            summ = household_solidarity.solidarity_summary(c)
            summ["households"] = household_solidarity.household_solidarity_ranking(c, limit=limit)
            return summ
        finally:
            c.close()

    @app.get("/api/relations/digest")
    def relation_digest_view():
        c = conn()
        try:
            from .. import relation_digest
            return relation_digest.build_relation_digest(c)
        finally:
            c.close()

    @app.get("/api/relations/asymmetries")
    def trust_asymmetries_view(limit: int = Query(10, le=25)):
        c = conn()
        try:
            from .. import trust_reciprocity
            return {"asymmetries": trust_reciprocity.find_trust_asymmetries(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/households/solidarity-brief")
    def household_solidarity_brief_view(limit: int = Query(5, le=20)):
        c = conn()
        try:
            from .. import household_solidarity
            return household_solidarity.household_wellbeing_snapshot(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/radio/bulletin")
    def radio_bulletin_view():
        c = conn()
        try:
            from .. import radio
            return radio.build_radio_civic_bulletin(c)
        finally:
            c.close()

    @app.get("/api/hardships/status")
    def hardships_status_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import hardship_events
            return hardship_events.hardship_status(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/town/crisis-pulse")
    def town_crisis_pulse_view():
        c = conn()
        try:
            import sqlite3
            from .. import crime, clique_rivalry

            grid_status = "normal"
            try:
                urow = c.execute(
                    "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
                ).fetchone()
                if urow and urow["grid_status"]:
                    grid_status = str(urow["grid_status"])
            except sqlite3.OperationalError:
                pass

            weather_severity = 0
            try:
                wrow = c.execute(
                    "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
                ).fetchone()
                if wrow and wrow["severity"] is not None:
                    weather_severity = int(wrow["severity"])
            except sqlite3.OperationalError:
                pass

            hardship_events_7d = 0
            try:
                latest = c.execute("SELECT MAX(day) AS d FROM hardship_events").fetchone()
                if latest and latest["d"] is not None:
                    hrow = c.execute(
                        "SELECT COUNT(*) AS n FROM hardship_events WHERE day > ?",
                        (int(latest["d"]) - 7,),
                    ).fetchone()
                    hardship_events_7d = int(hrow["n"] or 0) if hrow else 0
            except sqlite3.OperationalError:
                pass

            escalated_rivalries = 0
            try:
                riv = clique_rivalry.clique_rivalry_summary(c, limit=10)
                if isinstance(riv, list):
                    escalated_rivalries = sum(1 for r in riv if r.get("escalated"))
                elif isinstance(riv, dict):
                    escalated_rivalries = sum(
                        1 for r in riv.get("rivalries", []) if r.get("escalated")
                    )
            except Exception:
                pass

            boycotts_active = 0
            try:
                brow = c.execute("SELECT COUNT(*) AS n FROM boycotts").fetchone()
                boycotts_active = int(brow["n"] or 0) if brow else 0
            except sqlite3.OperationalError:
                pass

            top_coalition = None
            try:
                from .. import trust_coalitions
                coals = trust_coalitions.shared_rival_coalitions(c, limit=3)
                if coals:
                    top_coalition = next((x for x in coals if x.get("same_clique")), coals[0])
            except Exception:
                pass

            eff_offend = crime.effective_offend_prob(c)
            return {
                "top_coalition": top_coalition,
                "grid_status": grid_status,
                "weather_severity": weather_severity,
                "hardship_events_7d": hardship_events_7d,
                "escalated_rivalries": escalated_rivalries,
                "boycotts_active": boycotts_active,
                "crime_offend_prob": round(eff_offend, 5),
                "crime_elevated": eff_offend > crime.P_OFFEND * 1.15,
                "crime_catch_chance": round(crime.catch_chance(c), 5),
            }
        finally:
            c.close()

    @app.get("/api/gazette/civic-brief")
    def gazette_civic_brief_view(limit: int = Query(5, le=20)):
        c = conn()
        try:
            from .. import gazette_brief
            return gazette_brief.build_civic_brief(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/civic/reputation")
    def civic_reputation_view(limit: int = Query(12, le=50)):
        c = conn()
        try:
            from .. import civic_reputation
            return {
                "market_mood": civic_reputation.market_mood_context(c),
                "candidates": civic_reputation.candidate_civic_cards(c, limit=limit),
            }
        finally:
            c.close()

    @app.get("/api/civic/resilience")
    def civic_resilience_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import civic_resilience
            return civic_resilience.resilience_status(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/outside/status")
    def outside_status_view(limit: int = Query(14, le=60)):
        c = conn()
        try:
            from .. import outside_world
            return {
                "latest": outside_world.latest_status(c),
                "history": outside_world.recent_history(c, limit=limit),
            }
        finally:
            c.close()

    @app.get("/api/civic/guarantees")
    def civic_guarantees_view(
        limit: int = Query(20, le=50),
        kind: str | None = Query(None),
    ):
        c = conn()
        try:
            from .. import civic_guarantees
            return {
                "summary": civic_guarantees.guarantees_summary(c),
                "guarantees": civic_guarantees.recent_guarantees(c, limit=limit, kind=kind),
            }
        finally:
            c.close()

    @app.get("/api/relations/isolated")
    def trust_isolated_view(limit: int = Query(15, le=50), min_trust: float = Query(55.0)):
        c = conn()
        try:
            from .. import trust_isolated
            return {"residents": trust_isolated.isolated_residents(c, limit=limit, min_trust=min_trust)}
        finally:
            c.close()

    @app.get("/api/relations/fragile")
    def trust_fragile_view(
        limit: int = Query(15, le=50),
        min_trust: float = Query(60.0),
        max_reliability: float = Query(45.0),
    ):
        c = conn()
        try:
            from .. import trust_fragile
            return {
                "fragile": trust_fragile.fragile_ties(
                    c, limit=limit, min_trust=min_trust, max_reliability=max_reliability
                )
            }
        finally:
            c.close()

    @app.get("/api/relations/bonds")
    def trust_bonds_view(
        limit: int = Query(15, le=50),
        min_trust: float = Query(65.0),
        max_grudge: float = Query(5.0, ge=0.0),
    ):
        c = conn()
        try:
            from .. import trust_bonds
            return {
                "bonds": trust_bonds.mutual_bonds(
                    c, limit=limit, min_trust=min_trust, max_grudge=max_grudge
                )
            }
        finally:
            c.close()

    @app.get("/api/relations/hotspots")
    def trust_hotspots_view(limit: int = Query(15, le=50), min_grudge: float = Query(10.0, ge=1.0)):
        c = conn()
        try:
            from .. import trust_hotspots
            return {"hotspots": trust_hotspots.feud_hotspots(c, limit=limit, min_grudge=min_grudge)}
        finally:
            c.close()

    @app.get("/api/relations/brief")
    def trust_brief_view(limit: int = Query(5, le=20)):
        c = conn()
        try:
            from .. import trust_brief
            return trust_brief.relations_brief(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/dormant")
    def trust_dormant_view(
        limit: int = Query(15, le=100),
        min_age_days: int = Query(14, ge=1),
        current_day: int | None = Query(None, ge=0),
    ):
        c = conn()
        try:
            from .. import trust_dormant
            return {
                "ties": trust_dormant.dormant_ties(
                    c, current_day=current_day, min_age_days=min_age_days, limit=limit
                )
            }
        finally:
            c.close()

    @app.get("/api/relations/coalitions")
    def trust_coalitions_view(limit: int = Query(10, le=50), min_grudge: float = Query(10.0, ge=1.0)):
        c = conn()
        try:
            from .. import trust_coalitions
            return {"coalitions": trust_coalitions.shared_rival_coalitions(c, limit=limit, min_grudge=min_grudge)}
        finally:
            c.close()

    @app.get("/api/relations/mediators")
    def trust_mediators_view(
        a_id: int = Query(..., ge=1),
        b_id: int = Query(..., ge=1),
        limit: int = Query(5, le=25),
        min_trust: float = Query(60.0),
    ):
        c = conn()
        try:
            from .. import trust_mediators
            return {
                "a_id": a_id,
                "b_id": b_id,
                "mediators": trust_mediators.find_mediators(c, a_id, b_id, limit=limit, min_trust=min_trust),
            }
        finally:
            c.close()

    @app.get("/api/relations/polarity")
    def trust_polarity_view(limit: int = Query(10, le=50), min_raters: int = Query(2, ge=2)):
        c = conn()
        try:
            from .. import trust_polarity
            return {"residents": trust_polarity.polarizing_residents(c, limit=limit, min_raters=min_raters)}
        finally:
            c.close()

    @app.get("/api/relations/cohesion")
    def trust_cohesion_view():
        c = conn()
        try:
            from .. import trust_cohesion
            return trust_cohesion.town_cohesion(c)
        finally:
            c.close()

    @app.get("/api/relations/reach")
    def trust_reach_view(limit: int = Query(10, le=50), min_trust: float = Query(60.0)):
        c = conn()
        try:
            from .. import trust_reach
            return {"connectors": trust_reach.social_reach(c, limit=limit, min_trust=min_trust)}
        finally:
            c.close()

    @app.get("/api/relations/asymmetry")
    def trust_asymmetry_view(limit: int = Query(15, le=100), min_gap: float = Query(15.0, ge=0.0)):
        c = conn()
        try:
            from .. import trust_asymmetry
            return {"pairs": trust_asymmetry.asymmetric_pairs(c, limit=limit, min_gap=min_gap)}
        finally:
            c.close()

    @app.get("/api/relations/distribution")
    def trust_distribution_view():
        c = conn()
        try:
            from .. import trust_distribution
            return trust_distribution.trust_histogram(c)
        finally:
            c.close()

    @app.get("/api/relations/reliability")
    def trust_reliability_view(limit: int = Query(10, le=50)):
        c = conn()
        try:
            from .. import trust_reliability
            return trust_reliability.reliability_rankings(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/pair")
    def trust_pair_view(a_id: int = Query(..., ge=1), b_id: int = Query(..., ge=1)):
        c = conn()
        try:
            from .. import trust_pair
            return trust_pair.inspect_pair(c, a_id=a_id, b_id=b_id)
        finally:
            c.close()

    @app.get("/api/relations/grudges")
    def grudge_watch_view(limit: int = Query(15, le=100), min_grudge: float = Query(10.0, ge=0.0)):
        c = conn()
        try:
            from .. import grudge_watch
            return {"grudges": grudge_watch.active_grudges(c, limit=limit, min_grudge=min_grudge)}
        finally:
            c.close()

    @app.get("/api/relations/recent")
    def trust_recent_view(limit: int = Query(20, le=100), min_day: int = Query(0, ge=0)):
        c = conn()
        try:
            from .. import trust_recent
            return {"changes": trust_recent.recent_trust_changes(c, limit=limit, min_day=min_day)}
        finally:
            c.close()

    @app.get("/api/relations/dyads")
    def trust_dyads_view(limit: int = Query(10, le=50)):
        c = conn()
        try:
            from .. import trust_dyads
            return trust_dyads.top_mutual_dyads(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/leaderboard")
    def trust_leaderboard_view(limit: int = Query(10, le=50)):
        c = conn()
        try:
            from .. import trust_leaderboard
            return trust_leaderboard.trust_leaderboard(c, limit=limit)
        finally:
            c.close()

    @app.get("/api/relations/reasons")
    def trust_reasons_view(limit: int = Query(20, le=100)):
        c = conn()
        try:
            from .. import trust_reasons
            return {"reasons": trust_reasons.top_trust_reasons(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/relations/audit")
    def relation_audit_view():
        c = conn()
        try:
            from .. import relation_audit
            return relation_audit.audit_relations(c)
        finally:
            c.close()

    @app.get("/api/relations/bench")
    def relation_bench_view():
        c = conn()
        try:
            from .. import relation_benchmark
            return relation_benchmark.run_relation_benchmark(c)
        finally:
            c.close()

    @app.get("/api/gossip/pulse")
    def gossip_pulse_view(limit: int = Query(10, le=25)):
        c = conn()
        try:
            from .. import gossip_pulse
            return {"pulse": gossip_pulse.gossip_reputation_pulse(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/relations/brokers")
    def social_brokers_view(limit: int = Query(10, le=25)):
        c = conn()
        try:
            from .. import social_brokers
            return {"brokers": social_brokers.top_social_brokers(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/coalitions/morale")
    def clique_morale_view(limit: int = Query(15, le=30)):
        c = conn()
        try:
            from .. import clique_morale
            return {"cliques": clique_morale.clique_morale_snapshot(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/relations/milestones")
    def bond_milestones_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import trust_milestones
            return {"milestones": trust_milestones.list_bond_milestones(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/household-alliances/active")
    def active_alliances_view(limit: int = Query(10, le=25)):
        c = conn()
        try:
            from .. import household_visitors
            return {"alliances": household_visitors.list_active_alliances(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/relations/trends")
    def relation_trends_view(window_days: int = Query(14, le=90)):
        c = conn()
        try:
            from .. import relation_trends
            return relation_trends.compute_relation_trend(c, window_days=window_days)
        finally:
            c.close()

    @app.get("/api/relations/doctor")
    def relation_doctor_view():
        c = conn()
        try:
            from .. import relation_doctor
            return relation_doctor.run_relation_doctor(c, apply_indexes=False)
        finally:
            c.close()

    @app.get("/api/relations/feed")
    def relation_feed_view(limit: int = Query(20, le=50)):
        c = conn()
        try:
            from .. import relation_alerts_feed
            return {"events": relation_alerts_feed.recent_relational_events(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/relations/stats")
    def relation_stats_view():
        c = conn()
        try:
            from .. import relation_stats
            return relation_stats.relational_table_counts(c)
        finally:
            c.close()

    @app.get("/api/relations/overview")
    def relations_overview():
        c = conn()
        try:
            from .. import clique_rivalry, coalitions, gossip, household_ties, neighbor_aid, reconciliation, relation_alerts, social_graph, trust_ledger
            return {
                "social_graph": social_graph.social_graph_summary(c),
                "trust": trust_ledger.trust_summary(c),
                "coalitions": coalitions.coalitions_summary(c),
                "gossip": gossip.gossip_summary(c),
                "reconciliation": reconciliation.reconciliation_summary(c),
                "household_alliances": household_ties.household_cohesion_summary(c),
                "mutual_aid": neighbor_aid.mutual_aid_summary(c),
                "storylines": relation_alerts.relation_storylines(c),
                "clique_rivalries": clique_rivalry.clique_rivalry_summary(c),
                "health": __import__("miniville.relation_health", fromlist=["social_health_metrics"]).social_health_metrics(c),
            }
        finally:
            c.close()

    @app.get("/api/community-calendar")
    def community_calendar_view(limit: int = Query(40, le=200), club: str | None = None):
        c = conn()
        try:
            from .. import community_calendar
            return community_calendar.unified_timeline(c, limit=limit, club=club)
        finally:
            c.close()

    @app.get("/api/community-life")
    def community_life_view():
        c = conn()
        try:
            from .. import (
                baking, bandstand, birding, bookbindery, botany, ceramics, cinema,
                fermentation, ice_rink, kite_club, lanterns, marina, postcards,
                quilt, repair_cafe, seed_library, stargazing, tabletop,
                trivia_night, vinyl_swap,
            )
            return {
                "tabletop": tabletop.tabletop_summary(c),
                "marina": marina.marina_summary(c),
                "botany": botany.botany_summary(c),
                "postcards": postcards.postcards_summary(c),
                "ceramics": ceramics.ceramics_summary(c),
                "birding": birding.birding_summary(c),
                "quilt": quilt.quilt_summary(c),
                "cinema": cinema.cinema_summary(c),
                "fermentation": fermentation.fermentation_summary(c),
                "lanterns": lanterns.lanterns_summary(c),
                "baking": baking.baking_summary(c),
                "bandstand": bandstand.bandstand_summary(c),
                "repair_cafe": repair_cafe.repair_cafe_summary(c),
                "bookbindery": bookbindery.bookbindery_summary(c),
                "ice_rink": ice_rink.ice_rink_summary(c),
                "seed_library": seed_library.seed_library_summary(c),
                "kite_club": kite_club.kite_club_summary(c),
                "vinyl_swap": vinyl_swap.vinyl_swap_summary(c),
                "stargazing": stargazing.stargazing_summary(c),
                "trivia_night": trivia_night.trivia_night_summary(c),
            }
        finally:
            c.close()

    @app.get("/api/loans")
    def loans_view(status: str = "all", limit: int = Query(50, le=200)):
        c = conn()
        try:
            from .. import banking
            return {
                "counts": banking.loans_summary(c)["counts"],
                "loans": banking.list_loans(c, status=status, limit=limit),
            }
        finally:
            c.close()

    @app.get("/api/genealogy/{agent_id}")
    def genealogy_view(agent_id: int):
        c = conn()
        try:
            from .. import genealogy
            genealogy.backfill_lineage(c)
            c.commit()
            tree = genealogy.family_tree(c, agent_id)
            if not tree:
                raise HTTPException(404, "no such resident")
            return tree
        finally:
            c.close()

    @app.get("/api/dynasties")
    def dynasties_view(limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import genealogy
            genealogy.backfill_lineage(c)
            c.commit()
            return {"dynasties": genealogy.top_dynasties(c, limit=limit)}
        finally:
            c.close()

    @app.get("/api/arcs")
    def arcs_view(status: str = "active", limit: int = Query(15, le=50)):
        c = conn()
        try:
            from .. import arcs
            return {"arcs": arcs.list_arcs(c, status=status, limit=limit)}
        finally:
            c.close()

    @app.get("/api/tv")
    def tv_view(
        agent_id: int | None = None,
        place_id: int | None = None,
        max_movers: int = Query(10, ge=1, le=24),
        since: int = Query(0, ge=0),
        follow: int | None = None,
        follow_place: int | None = None,
    ):
        c = conn()
        try:
            from .. import tv
            return tv.tv_director_snapshot(
                c,
                focus_agent_id=agent_id or follow,
                focus_place_id=place_id or follow_place,
                max_movers=max_movers,
                since_event_id=since,
                follow_agent_id=follow,
                follow_place_id=follow_place,
            )
        finally:
            c.close()

    @app.post("/api/tv/step")
    def tv_step_view(ticks: int = Query(1, ge=1, le=6)):
        with _step_lock:
            c = conn()
            try:
                from .. import tv
                return tv.tv_step(c, ticks=ticks)
            finally:
                c.close()

    # resident portraits live outside the repo (D:\miniville by default)
    av_dir = Path(os.environ.get("MINIVILLE_AVATARS_DIR", r"D:\miniville\avatars"))
    if av_dir.is_dir():
        app.mount("/avatars", StaticFiles(directory=av_dir), name="avatars")
    app.mount("/", StaticFiles(directory=STATIC, html=True), name="static")
    return app


def serve(db_path: str | None, host: str, port: int,
          live_step_seconds: float = 0.0) -> None:
    import threading
    import time
    import uvicorn
    app = create_app(db_path)
    if live_step_seconds and live_step_seconds > 0:
        interval = max(1.5, float(live_step_seconds))
        def _bg_runner() -> None:
            from .. import engine
            while True:
                time.sleep(interval)
                try:
                    c = dbmod.connect(db_path or dbmod.DEFAULT_DB)
                    try:
                        seed = dbmod.get_meta(c, "seed", "miniville") or "miniville"
                        engine.step(c, seed)
                    finally:
                        c.close()
                except Exception:
                    pass
        t = threading.Thread(target=_bg_runner, daemon=True, name="miniville-tv-stepper")
        t.start()
    uvicorn.run(app, host=host, port=port, log_level="warning")
