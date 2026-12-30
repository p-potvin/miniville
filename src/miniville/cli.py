"""miniville CLI: init | run | status | inspect | chronicle | narrate."""
from __future__ import annotations

import argparse
import json
import sqlite3
import sys
from pathlib import Path

from . import db as dbmod

# The Windows console defaults to cp1252, and a stray non-ASCII character in
# any command's output (the `·` separators, an em dash in a chronicle) makes
# the whole write fail — silently, in a piped shell. Force UTF-8 so no command
# can lose its output to a punctuation mark.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8", errors="replace")
    except Exception:                                   # noqa: BLE001
        pass


def _conn(args) -> sqlite3.Connection:
    conn = dbmod.connect(args.db)
    return conn


def cmd_init(args) -> int:
    from . import economy
    from .ingest import populate
    conn = dbmod.connect(args.db)
    dbmod.init_db(conn)
    stats = populate(conn, args.dataset, args.agents, seed=args.seed)
    dbmod.set_meta(conn, "seed", args.seed)
    dbmod.set_meta(conn, "tick", "0")
    from . import individual
    from . import ambitions
    from . import civic_projects
    from . import mentorship
    from . import neighborhood
    economy.ensure_businesses(conn)
    individual.ensure_profiles(conn, args.seed)
    mentorship.ensure_traditions(conn, args.seed)
    neighborhood.ensure_districts(conn)
    civic_projects.ensure_projects(conn)
    ambitions.assign_ambitions(conn, 0, args.seed)
    conn.commit()
    # a town comes with its congregations and clubs already in it
    from .groups import assign_faith, form_groups, refresh_standing
    faith = assign_faith(conn)
    founded = form_groups(conn, 0, args.seed)
    refresh_standing(conn)
    mentorship.pair_mentors(conn, 0, args.seed)
    conn.commit()
    print(f"Miniville populated: {stats}")
    print(f"  faith parsed from personas: {faith['named']} named, "
          f"{faith['inherited']} children inherited")
    print(f"  affiliations founded: {len(founded['founded'])}")
    return 0


def cmd_economy(args) -> int:
    from . import economy
    conn = dbmod.connect(args.db)
    economy.ensure_businesses(conn)
    conn.commit()
    s = economy.economy_stats(conn)
    print(f"money supply:    ${s['money_supply_cents'] / 100:,.0f}")
    print(f"median wallet:   ${s['median_balance_cents'] / 100:,.0f}   "
          f"mean ${s['mean_balance_cents'] / 100:,.0f}")
    print(f"residents in debt: {s['in_debt']}")
    print(f"town purse:      ${s['town_purse_cents'] / 100:,.0f}   "
          f"(public payroll ${s['public_payroll_week_cents'] / 100:,.0f}/week)")
    print(f"unemployment:    {s['unemployment'] * 100:.1f}%")
    print(f"wage index:      {s['wage_index'] * 100:.0f}% of baseline")
    print(f"businesses:      {s['businesses_open']} open, "
          f"{s['businesses_closed']} closed")
    print()
    print(f"{'business':<30} {'status':<7} {'balance':>12} {'rev/day':>10} "
          f"{'pay/day':>10} {'px':>5}  owner")
    for r in conn.execute(
            """SELECT p.name, p.kind, b.status, b.balance_cents, b.revenue_total,
                      b.payroll_total, b.price_index, b.last_settled_day,
                      b.revenue_today, b.payroll_today, o.name owner,
                      b.founded_tick
               FROM businesses b JOIN places p ON p.id=b.place_id
               LEFT JOIN agents o ON o.id=b.owner_id
               ORDER BY b.balance_cents"""):
        owner = (r["owner"] or "-") + (" (founded)" if r["founded_tick"] is not None else "")
        print(f"{r['name']:<30} {r['status']:<7} "
              f"${r['balance_cents'] / 100:>11,.0f} "
              f"${r['revenue_today'] / 100:>9,.0f} ${r['payroll_today'] / 100:>9,.0f} "
              f"{r['price_index']:>5.2f}  {owner}")
    if args.days:
        print()
        print(f"{'day':>4} {'revenue':>12} {'payroll':>12} {'rent':>10} "
              f"{'spending':>10} {'supply':>14} {'unemp':>7} {'closed':>7}")
        for r in conn.execute(
                "SELECT * FROM economy_days WHERE money_supply_cents > 0 "
                "ORDER BY day DESC LIMIT ?", (args.days,)):
            print(f"{r['day']:>4} ${r['revenue_cents'] / 100:>11,.0f} "
                  f"${r['payroll_cents'] / 100:>11,.0f} "
                  f"${r['rent_cents'] / 100:>9,.0f} "
                  f"${r['spending_cents'] / 100:>9,.0f} "
                  f"${r['money_supply_cents'] / 100:>13,.0f} "
                  f"{r['unemployment_bp'] / 100:>6.1f}% {r['businesses_closed']:>7}")
    return 0


def cmd_run(args) -> int:
    from .engine import run
    conn = dbmod.connect(args.db)
    seed = dbmod.get_meta(conn, "seed", "miniville")
    assert seed is not None
    run(conn, args.ticks, seed, verbose=True)
    print(f"done. tick={dbmod.get_meta(conn,'tick')}")
    return 0


def cmd_status(args) -> int:
    conn = dbmod.connect(args.db)
    from .seasons import fmt_date, holiday_for, season_of
    from .timekeeper import day_of
    from .timekeeper import fmt_tick
    tick = int(dbmod.get_meta(conn, "tick", "0") or 0)
    print(f"time: {fmt_tick(tick)} (tick {tick})")
    day = day_of(tick)
    print(f"date: {fmt_date(day)} ({season_of(day)})")
    holiday = holiday_for(conn, day)
    if holiday:
        print(f"holiday: {holiday.name}")
    alive = conn.execute("SELECT COUNT(*) c FROM agents WHERE alive=1").fetchone()["c"]
    dead = conn.execute("SELECT COUNT(*) c FROM agents WHERE alive=0").fetchone()["c"]
    print(f"  residents: {alive} alive, {dead} deceased")
    for t in ("households", "places", "events", "relationships"):
        c = conn.execute(f"SELECT COUNT(*) c FROM {t}").fetchone()["c"]
        print(f"  {t}: {c}")
    moods = conn.execute(
        """SELECT s.mood, COUNT(*) c FROM agent_state s JOIN agents a ON a.id=s.agent_id
           WHERE a.alive=1 GROUP BY s.mood ORDER BY c DESC""").fetchall()
    print("  moods:", {m["mood"]: m["c"] for m in moods})
    labels = conn.execute(
        "SELECT label, COUNT(*) c FROM relationships GROUP BY label ORDER BY c DESC").fetchall()
    print("  relationships:", {l["label"]: l["c"] for l in labels})
    from . import economy
    print("  economy:", economy.economy_line(conn))
    # The ledger should never hold events dated after the clock. A probe that
    # wrote into the live DB (see docs/STATE.md, Fri 09 Oct 2026) or a restore
    # that rolled the clock back leaves rows from the future; say so loudly
    # rather than letting them show up as future-dated rows in the observer UI.
    future = conn.execute("SELECT COUNT(*) c FROM events WHERE tick > ?",
                          (tick,)).fetchone()["c"]
    if future:
        newest = conn.execute("SELECT MAX(tick) FROM events").fetchone()[0]
        print(f"  !! ledger/clock mismatch: {future} events dated after the clock "
              f"(now tick {tick}, newest tick {newest})")
    return 0


def cmd_inspect(args) -> int:
    conn = dbmod.connect(args.db)
    a = conn.execute(
        "SELECT * FROM agents WHERE name LIKE ? OR id=?", (f"%{args.who}%", args.who if str(args.who).isdigit() else -1)
    ).fetchone()
    if not a:
        print("no such agent")
        return 1
    st = conn.execute("SELECT * FROM agent_state WHERE agent_id=?", (a["id"],)).fetchone()
    print(f"{a['name']} — {a['age']} {a['sex']}, {a['occupation']}")
    from .individual import resident_summary
    ind = resident_summary(conn, a["id"])
    print(f"  from {a['origin_city']}, {a['origin_state']}; status={a['marital_status']}")
    print(f"  temperament: {ind['archetype']} (chronotype={ind['chronotype']}, knack={ind['knack']}"
          + (f", favorite={ind['favorite_place']}" if ind.get("favorite_place") else "") + ")")
    if ind.get("ambition"):
        am = ind["ambition"]
        print(f"  ambition: {am['label']} ({am['status']}, {am['progress']*100:.0f}%)")
    if ind.get("household_tradition"):
        print(f"  household tradition: {ind['household_tradition']}")
    if ind.get("mentor"):
        m = ind["mentor"]
        print(f"  mentor: {m['name']} in {m['craft']} ({m['status']}, {m['lessons']}/{m['target_lessons']} lessons)")
    if ind.get("apprentices"):
        apps = ", ".join(f"{ap['name']} ({ap['craft']}, {ap['status']})" for ap in ind["apprentices"])
        print(f"  apprentices: {apps}")
    if ind.get("keepsakes"):
        ks = ", ".join(f"{k['title']} (by {k['creator_name']}, gen {k['generations']})" for k in ind["keepsakes"])
        print(f"  keepsakes: {ks}")
    if ind.get("ribbons"):
        rbs = ", ".join(f"{rb['title']} (Day {rb['day']})" for rb in ind["ribbons"])
        print(f"  blue ribbons: {rbs}")
    if ind.get("diary"):
        print(f"  latest diary: {ind['diary'][0]['entry']}")
    print(f"  persona: {(a['persona'] or '')[:240]}")
    print(f"  hobbies: {a['hobbies_json']}")
    print(f"  state: energy={st['energy']:.0f} hunger={st['hunger']:.0f} "
          f"social={st['social']:.0f} fun={st['fun']:.0f} stress={st['stress']:.0f} "
          f"mood={st['mood']} money=${st['money_cents']/100:.2f}")
    rels = conn.execute(
        """SELECT r.*, x.name FROM relationships r
           JOIN agents x ON x.id = (CASE WHEN r.a_id=? THEN r.b_id ELSE r.a_id END)
           WHERE r.a_id=? OR r.b_id=? ORDER BY r.familiarity DESC LIMIT 12""",
        (a["id"], a["id"], a["id"])).fetchall()
    for r in rels:
        print(f"  rel: {r['name']:<24} {r['label']:<14} fam={r['familiarity']:.0f} aff={r['affinity']:+.0f} rom={r['romance']:.0f}")
    evs = conn.execute(
        "SELECT * FROM events WHERE a_id=? OR b_id=? ORDER BY id DESC LIMIT 10",
        (a["id"], a["id"])).fetchall()
    from .events import describe
    for e in evs:
        print(f"  ev[{e['tick']}]: {describe(conn, e)}")
    from .memory import memory_digest
    print("  memories:")
    print(memory_digest(conn, a["id"]))
    return 0




def cmd_fate(args) -> int:
    from . import individual
    conn = dbmod.connect(args.db)
    seed = dbmod.get_meta(conn, "seed", "miniville") or "miniville"
    out = individual.inject_fate(conn, args.who, args.kind, seed=seed)
    print(out["message"])
    return 0 if out["ok"] else 1


def cmd_traits(args) -> int:
    from . import individual
    conn = dbmod.connect(args.db)
    stats = individual.town_individualism_stats(conn)
    print("chronotypes:", stats["chronotypes"])
    print("top archetypes:", stats["top_archetypes"])
    if stats["favorite_places"]:
        print("favorite third places:")
        for fp in stats["favorite_places"]:
            print(f"  {fp['venue']:<28} {fp['regulars']} regulars")
    if stats["personal_event_counts"]:
        print("personal happenings on record:", stats["personal_event_counts"])
    return 0


def cmd_monologue(args) -> int:
    from .narrator import narrate_resident
    conn = dbmod.connect(args.db)
    a = conn.execute(
        "SELECT id FROM agents WHERE name LIKE ? OR id=?",
        (f"%{args.who}%", args.who if str(args.who).isdigit() else -1),
    ).fetchone()
    if not a:
        print("no such agent")
        return 1
    print(narrate_resident(conn, a["id"], provider=args.provider))
    return 0




def cmd_projects(args) -> int:
    from .civic_projects import list_projects
    conn = dbmod.connect(args.db)
    rows = list_projects(conn)
    print(f"{'project':<40} {'district':<18} {'status':<10} {'funded':>13} {'hours':>7}")
    for r in rows:
        fstr = f"${r['funded_cents']/100:,.0f}/${r['target_cents']/100:,.0f}"
        hstr = f"{r['volunteer_hours']}/{r['target_hours']}"
        print(f"  {r['title'][:38]:<38} {r['district']:<18} {r['status']:<10} {fstr:>13} {hstr:>7}")
    return 0


def cmd_health(args) -> int:
    from .health import health_stats
    conn = dbmod.connect(args.db)
    s = health_stats(conn)
    print(f"average vitality:    {s['avg_vitality']:.1f} / 100")
    print(f"high vitality (>=75): {s['high_vitality']} residents   low (<45): {s['low_vitality']} residents")
    print(f"currently sick:      {s['currently_sick']} residents")
    print(f"hospital clinicians: {s['hospital_clinicians']} on staff")
    print(f"medical rounds:      {s['treatments_total']} treatments, {s['checkups_total']} preventive checkups")
    if s["vital_seniors"]:
        print("most vital seniors:")
        for sr in s["vital_seniors"]:
            print(f"  {sr['name']:<24} age {sr['age']:<3} vitality {sr['vitality']:.1f}")
    return 0


def cmd_diary(args) -> int:
    from .correspondence import diary_of, list_diaries
    conn = dbmod.connect(args.db)
    if args.who:
        a = conn.execute(
            "SELECT id, name FROM agents WHERE name LIKE ? OR id=?",
            (f"%{args.who}%", args.who if str(args.who).isdigit() else -1),
        ).fetchone()
        if not a:
            print("no such agent")
            return 1
        rows = diary_of(conn, int(a["id"]), limit=args.limit)
    else:
        rows = list_diaries(conn, limit=args.limit)
    if not rows:
        print("no diary entries recorded yet")
        return 0
    for r in rows:
        print(f"  [day {r['day']:>3}] {r['name']} ({r['kind']}): {r['entry']}")
    return 0


def cmd_competitions(args) -> int:
    from .competitions import list_competitions
    conn = dbmod.connect(args.db)
    rows = list_competitions(conn, limit=args.limit)
    if not rows:
        print("no town competitions held yet")
        return 0
    print(f"{'day':>4}  {'competition':<36} {'winner':<20} {'runner-up':<20} {'entrants':>8}")
    for r in rows:
        print(f"  {r['day']:>3}  {r['title'][:34]:<36} {r['winner_name'][:18]:<20} "
              f"{(r['runner_up_name'] or '-'):<20} {r['entrants']:>8}")
    return 0


def cmd_milestones(args) -> int:
    from .milestones import list_milestones
    conn = dbmod.connect(args.db)
    rows = list_milestones(conn, limit=args.limit)
    if not rows:
        print("no personal milestones recorded yet")
        return 0
    for r in rows:
        print(f"  [day {r['day']:>3}] {r['text']}")
    return 0


def cmd_culture(args) -> int:
    from .culture import list_cultural_commons
    conn = dbmod.connect(args.db)
    rows = list_cultural_commons(conn, limit=args.limit)
    if not rows:
        print("no cultural works exhibited yet")
        return 0
    print(f"{'title':<36} {'kind':<11} {'creator':<18} {'venue':<26} {'admirers':>8}")
    for r in rows:
        print(f"  {r['title'][:34]:<34} {r['kind'][:10]:<11} "
              f"{r['creator_name'][:16]:<18} {(r['venue_name'] or '-'):<26} {r['appreciations']:>8}")
    return 0


def cmd_keepsakes(args) -> int:
    from .keepsakes import list_keepsakes
    conn = dbmod.connect(args.db)
    rows = list_keepsakes(conn, heirlooms_only=args.heirlooms, limit=args.limit)
    if not rows:
        print("no keepsakes on record yet")
        return 0
    print(f"{'title':<38} {'kind':<11} {'creator':<20} {'owner':<20} {'gen':>3}")
    for r in rows:
        print(f"  {r['title'][:36]:<36} {r['kind'][:10]:<11} "
              f"{r['creator_name'][:18]:<20} {r['owner_name'][:18]:<20} {r['generations']:>3}")
    return 0


def cmd_neighborhoods(args) -> int:
    from .neighborhood import neighborhood_stats
    conn = dbmod.connect(args.db)
    rows = neighborhood_stats(conn)
    print(f"{'district':<20} {'residents':>9} {'cohesion':>9} {'vigilance':>10}  last activity")
    for r in rows:
        last = f"{r['last_event_kind']} (day {r['last_event_day'] + 1})" if r['last_event_kind'] else "-"
        print(f"  {r['district']:<18} {r['residents']:>9} "
              f"{r['cohesion']*100:>8.0f}% {r['vigilance']*100:>9.0f}%  {last}")
    return 0


def cmd_mentorships(args) -> int:
    from .mentorship import list_mentorships, tradition_stats
    conn = dbmod.connect(args.db)
    rows = list_mentorships(conn, status=args.status, limit=args.limit)
    if not rows:
        print("no mentorships matching filter")
    else:
        print(f"{'mentor':<22} {'apprentice':<22} {'craft':<20} {'status':<10} {'lessons':>7}")
        for r in rows:
            prog = f"{r['lessons']}/{r['target_lessons']}"
            print(f"  {r['mentor_name'][:20]:<20} {r['apprentice_name'][:20]:<20} "
                  f"{r['craft'][:18]:<18} {r['status']:<10} {prog:>7}")
    trads = tradition_stats(conn)[:6]
    if trads:
        print("\nhousehold traditions:")
        for t in trads:
            print(f"  {t['tradition']:<38} {t['households']} households ({t['residents']} residents)")
    return 0


def cmd_ambitions(args) -> int:
    from .ambitions import list_ambitions
    conn = dbmod.connect(args.db)
    rows = list_ambitions(conn, status=args.status, limit=args.limit)
    if not rows:
        print("no ambitions matching filter")
        return 0
    print(f"{'resident':<24} {'ambition':<38} {'status':<10} {'progress':>8}")
    for r in rows:
        print(f"  {r['name'][:22]:<22} {r['label'][:36]:<36} {r['status']:<10} {r['progress']*100:7.0f}%")
    return 0




def cmd_pets(args) -> int:
    from .pets import pet_summary
    conn = dbmod.connect(args.db)
    summary = pet_summary(conn)
    print(f"=== Household Pets ({summary['total_pets']} total: {summary['dogs']} dogs, {summary['cats']} cats) ===")
    print(f"  park dog-walk encounters: {summary['pet_encounters']} · lost-pet reunions: {summary['reunions']}")
    for p in summary["pets"][: args.limit]:
        print(f"  {p['name']:12s} ({p['breed']} {p['species']}) · {p['household_name']} ({p['owner_name']}) — {p['quirk']}")
    return 0


def cmd_market(args) -> int:
    from .flea_market import market_summary
    conn = dbmod.connect(args.db)
    summary = market_summary(conn)
    print(f"=== Weekend Flea Market ({summary['total_trades']} sales · ${summary['total_volume_cents']/100:,.0f} volume) ===")
    for t in summary["recent_trades"][: args.limit]:
        print(f"  Day {t['day']+1:3d}: {t['buyer_name']} bought {t['item_title']} from {t['seller_name']} (${t['price_cents']/100:,.0f})")
    return 0


def cmd_youth(args) -> int:
    from .youth import youth_summary
    conn = dbmod.connect(args.db)
    summary = youth_summary(conn)
    print(f"=== Youth Discovery & Scholarships ({summary['discoveries']} discoveries · {summary['scholarships']} scholarships) ===")
    for item in summary["recent"][: args.limit]:
        print(f"  Day {item['day']:3d} [{item['tag']}]: {item['name']} — {item['text']}")
    return 0


def cmd_history(args) -> int:
    from .history import history_summary
    conn = dbmod.connect(args.db)
    summary = history_summary(conn)
    print("=== Miniville Historical Eras ===")
    for e in summary["eras"]:
        print(f"  {e['name']} [{e['theme']}]: {e['summary']}")
    print("\n=== Miniville Hall of Fame ===")
    for h in summary["hall_of_fame"]:
        print(f"  {h['category']:24s}: {h['name']} ({h['metric']} · {h['detail']})")
    return 0


def cmd_radio(args) -> int:
    from .radio import radio_summary
    conn = dbmod.connect(args.db)
    summary = radio_summary(conn)
    print(f"=== WMNV 94.3 FM Community Radio ({summary['total_broadcasts']} broadcasts: {summary['oral_histories']} oral histories, {summary['live_music_sessions']} live sessions) ===")
    for b in summary["recent"][: args.limit]:
        print(f"  Day {b['day']+1:3d} [{b['show_kind']}]: {b['title']} — {b['transcript']}")
    return 0


def cmd_guilds(args) -> int:
    from .guilds import guilds_summary
    conn = dbmod.connect(args.db)
    summary = guilds_summary(conn)
    print(f"=== Miniville Craft Guilds ({summary['total_guilds']} guilds · {summary['total_members']} members · {summary['total_masterpieces']} masterpieces · ${summary['total_patronage_cents']/100:,.0f} grants) ===")
    for g in summary["guilds"]:
        print(f"  {g['name']:36s} ({g['craft']}) · {g['members_count']:2d} members · Master: {g['master_name'] or 'none'} · {g['masterpieces_count']} masterpieces")
    return 0


def cmd_harvest(args) -> int:
    from .harvest import harvest_summary
    conn = dbmod.connect(args.db)
    summary = harvest_summary(conn)
    print(f"=== Seasonal Harvest Co-op ({summary['boxes_sold']} boxes sold [${summary['total_volume_cents']/100:,.0f}] · {summary['baskets_shared']} surplus baskets shared) ===")
    for h in summary["recent"][: args.limit]:
        print(f"  Day {h['day']+1:3d} [{h['season']} {h['kind']}]: {h['grower_name']} -> {h['recipient_name']}: {h['produce_item']} (${h['price_cents']/100:,.0f})")
    return 0


def cmd_sports(args) -> int:
    from .sports import sports_summary
    conn = dbmod.connect(args.db)
    summary = sports_summary(conn)
    print(f"=== Inter-District Sports League ({summary['total_matches']} Saturday derbies) ===")
    for s in summary["standings"]:
        print(f"  {s['team']:24s} ({s['district']:10s}): {s['wins']}W - {s['losses']}L (PF {s['points_for']})")
    if summary["recent_matches"]:
        print("\n=== Recent Saturday Derbies ===")
        for m in summary["recent_matches"][: args.limit]:
            print(f"  Day {m['day']+1:3d}: {m['summary']}")
    return 0




def cmd_brigade(args) -> int:
    from .fire_brigade import brigade_summary
    conn = dbmod.connect(args.db)
    summary = brigade_summary(conn)
    print(f"=== Volunteer Fire Brigade ({summary['total_volunteers']} volunteers · {summary['captains']} captains · {summary['total_drills']} drills · {summary['total_rebuilds']} rebuilds) ===")
    for v in summary["roster"][: args.limit]:
        print(f"  {v['name']:22s} [{v['role']:9s} · {v['district']:12s}] vitality {v['vitality']} · {v['drills_completed']} drills · {v['rescues_count']} rebuilds")
    return 0


def cmd_bookclub(args) -> int:
    from .book_club import book_club_summary
    conn = dbmod.connect(args.db)
    summary = book_club_summary(conn)
    print(f"=== Miniville Literary Circle ({summary['total_selections']} selections · ${summary['total_royalties_cents']/100:,.0f} local author royalties) ===")
    for b in summary["selections"][: args.limit]:
        auth = b["author_name"] or "Traditional"
        print(f"  Day {b['day']+1:3d} [{b['season']}]: '{b['title']}' by {auth} ({b['readers_count']} readers · ${b['royalty_cents']/100:,.0f} royalties)")
    return 0


def cmd_renovations(args) -> int:
    from .renovations import renovations_summary
    conn = dbmod.connect(args.db)
    summary = renovations_summary(conn)
    print(f"=== Home Renovations & Porch Additions ({summary['total_renovations']} upgrades · ${summary['total_spent_cents']/100:,.0f} paid to local builders) ===")
    for r in summary["recent"][: args.limit]:
        print(f"  Day {r['day']+1:3d}: {r['household_name']} ({r['district']}) hired {r['builder_name']} for {r['title']} (${r['cost_cents']/100:,.0f})")
    return 0


def cmd_jubilee(args) -> int:
    from .jubilee import jubilee_summary
    conn = dbmod.connect(args.db)
    summary = jubilee_summary(conn)
    print(f"=== Founders' Jubilee & Time Capsules ({summary['total_capsules']} capsules sealed) ===")
    for c in summary["capsules"]:
        print(f"  Day {c['day']+1:3d}: {c['theme']} · Key to Miniville: {c['honouree_name']} (${c['honorarium_cents']/100:,.0f}) · Items: {', '.join(c['items'])}")
    return 0




def cmd_theater(args) -> int:
    from .theater import theater_summary
    conn = dbmod.connect(args.db)
    summary = theater_summary(conn)
    print(f"=== Miniville Players Theater ({summary['total_productions']} productions · ${summary['total_box_office_cents']/100:,.0f} box office) ===")
    for p in summary["productions"][: args.limit]:
        print(f"  Day {p['day']+1:3d} [{p['season']}]: '{p['title']}' by {p['playwright_name']} (starring {p['lead_actor_name']}, {p['audience_count']} attendees, ${p['box_office_cents']/100:,.0f})")
    return 0


def cmd_toollibrary(args) -> int:
    from .commons_library import commons_library_summary
    conn = dbmod.connect(args.db)
    summary = commons_library_summary(conn)
    print(f"=== Tool Library, Seed Bank & Orchard ({summary['total_loans']} loans/gleanings · ${summary['total_endowment_cents']/100:,.0f} patron endowments) ===")
    for t in summary["recent"][: args.limit]:
        print(f"  Day {t['day']+1:3d} [{t['item_kind']}]: {t['borrower_name']} borrowed {t['item_name']} from steward {t['steward_name']} (${t['endowment_cents']/100:,.0f} endowment)")
    return 0


def cmd_plaques(args) -> int:
    from .plaques import plaques_summary
    conn = dbmod.connect(args.db)
    summary = plaques_summary(conn)
    print(f"=== Municipal Historical Plaques & Walking Tours ({summary['total_plaques']} plaques · ${summary['total_tips_cents']/100:,.0f} docent tips) ===")
    for hp in summary["plaques"][: args.limit]:
        print(f"  Day {hp['day']+1:3d}: {hp['title']} — {hp['inscription']}")
    return 0


def cmd_sabbaticals(args) -> int:
    from .sabbaticals import sabbaticals_summary
    conn = dbmod.connect(args.db)
    summary = sabbaticals_summary(conn)
    print(f"=== Resident Sabbaticals, Memoirs & Masterclasses ({summary['total_sabbaticals']} sessions · ${summary['total_stipends_cents']/100:,.0f} Lyceum stipends) ===")
    for sb in summary["recent"][: args.limit]:
        print(f"  Day {sb['day']+1:3d} [{sb['kind']}]: {sb['title']} at {sb['venue_name'] or 'Library'} ({sb['attendees_count']} attendees · ${sb['stipend_cents']/100:,.0f})")
    return 0


def cmd_sync(args) -> int:
    """Print structured inter-agent claims and operator priority queue."""
    repo_root = Path(__file__).resolve().parent.parent.parent
    sync_file = repo_root / "docs" / "AGENT_SYNC.md"
    if not sync_file.is_file():
        print("no docs/AGENT_SYNC.md found")
        return 1
    text = sync_file.read_text(encoding="utf-8")
    for section in ("## Operator Priority Queue", "## Claims"):
        if section in text:
            block = text.split(section, 1)[1].split("\n## ", 1)[0].strip()
            print(section); print(block); print()
    return 0


def cmd_chronicle(args) -> int:
    conn = dbmod.connect(args.db)
    row = conn.execute(
        "SELECT * FROM chronicle WHERE day=?", (args.day - 1,)).fetchone()
    if row:
        print(row["text"])
    else:
        print(f"no chronicle for day {args.day}")
    return 0


def cmd_digest(args) -> int:
    from .chronicle import day_digest
    conn = dbmod.connect(args.db)
    print(day_digest(conn, args.day - 1, max_events=args.max))
    return 0


def cmd_narrate_write(args) -> int:
    from .chronicle import write_narrative
    conn = dbmod.connect(args.db)
    if args.file:
        text = Path(args.file).read_text(encoding="utf-8")
    else:
        text = sys.stdin.read()
    if not text.strip():
        print("empty narrative — nothing written")
        return 1
    write_narrative(conn, args.day - 1, text, source=args.source)
    print(f"narrative stored for day {args.day} (source={args.source}, {len(text)} chars)")
    return 0


def cmd_narrate(args) -> int:
    from .narrator import narrate_events, spend_report
    conn = dbmod.connect(args.db)
    lines = narrate_events(conn, args.day - 1, provider=args.provider,
                           hf_model=args.hf_model,
                           ollama_model=args.ollama_model,
                           vw_model=args.vw_model,
                           max_calls=args.max)
    for l in lines:
        print(l)
        print()
    print(spend_report(conn))
    return 0


def cmd_immigrate(args) -> int:
    from .db import get_meta
    from .growth import immigrate
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    tick = int(get_meta(conn, "tick", "0") or 0)
    n = immigrate(conn, args.n, tick, seed, dataset_dir=args.dataset)
    total = conn.execute("SELECT COUNT(*) c FROM agents").fetchone()["c"]
    print(f"{n} newcomer(s) arrived; population now {total}")
    return 0


def cmd_year_in_review(args) -> int:
    from .db import get_meta
    from .newspaper import year_in_review
    conn = dbmod.connect(args.db)
    day = int(get_meta(conn, "tick", "0") or 0) // 48
    year = args.year or max(1, day // 365 + (1 if day % 365 else 0))
    print(year_in_review(conn, year))
    return 0


def cmd_influence(args) -> int:
    from .conflict import influence_of, most_influential
    conn = dbmod.connect(args.db)
    rows = most_influential(conn, args.top)
    if not rows:
        print("nobody has any influence yet")
        return 0
    print(f"{'resident':24s} {'influence':>9s}  {'standing':>8s}  {'rank':>4s}  "
          f"{'seat':>4s}  {'leads':>5s}")
    for r in rows:
        aid = r["id"]
        job = conn.execute(
            "SELECT rank FROM jobs WHERE agent_id=?", (aid,)).fetchone()
        seat = conn.execute("SELECT COUNT(*) n FROM council WHERE agent_id=?",
                            (aid,)).fetchone()["n"]
        leads = conn.execute(
            """SELECT COUNT(*) n FROM memberships WHERE agent_id=? AND role='officer'""",
            (aid,)).fetchone()["n"]
        standing = conn.execute("SELECT standing FROM agents WHERE id=?",
                                (aid,)).fetchone()["standing"]
        print(f"  {r['name'][:22]:22s} {r['influence']:9.2f} {standing or 0:8d}  "
              f"{job['rank'] if job else 0:4d}  {seat:4d}  {leads:5d}")
    return 0


def cmd_council(args) -> int:
    from .db import get_meta
    from .politics import POLICIES, council, next_election_day, policy
    conn = dbmod.connect(args.db)
    day = int(get_meta(conn, "tick", "0") or 0) // 48
    seats = council(conn)
    if not seats:
        print("no council seated yet — run `election`")
    else:
        print(f"{'seat':4s} {'councillor':22s} {'district':18s} {'votes':>6s} "
              f"{'wallet':>10s} {'out of work':>11s}")
        for s in seats:
            print(f"  {s['seat']:<2d} {s['name'] or '?':22s} {s['district'] or '?':18s} "
                  f"{s['backers']:6d} {s['backers_wallet'] / 100:10,.0f} "
                  f"{s['backers_unemployed'] * 100:10.0f}%")
    med = conn.execute(
        """SELECT s.money_cents m FROM agent_state s JOIN agents a ON a.id=s.agent_id
           WHERE a.alive=1 AND a.is_child=0 ORDER BY s.money_cents""").fetchall()
    if med:
        print(f"\nadult median wallet ${med[len(med) // 2]['m'] / 100:,.0f} "
              f"— a district below it wants the wage floor raised, a district "
              f"more out of work than average wants rent and the levy raised")
    print(f"next election: day {next_election_day(conn)} (now day {day})")
    print(f"{'policy':18s} {'now':>8s} {'default':>8s}   range")
    for name, (default, low, high, _step) in sorted(POLICIES.items()):
        print(f"  {name:16s} {policy(conn, name):8.3f} {default:8.3f}   "
              f"{low} - {high}")
    return 0


def cmd_election(args) -> int:
    from .db import get_meta
    from .politics import hold_election
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    tick = int(get_meta(conn, "tick", "0") or 0)
    out = hold_election(conn, tick, seed)
    conn.commit()
    if not out["seated"]:
        print("nobody stood for office")
        return 0
    print(f"turnout {out['turnout']}")
    for s in out["seated"]:
        print(f"  seat {s['seat']}: {s['name']} — {s['votes']} votes "
              f"({s['district'] or 'no fixed address'})")
    return 0


def cmd_motion(args) -> int:
    from .db import get_meta
    from .politics import consider_motion
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    tick = int(get_meta(conn, "tick", "0") or 0)
    out = consider_motion(conn, tick, seed)
    conn.commit()
    if not out:
        print("no council seated, or the policy is already at its rail")
        return 0
    verdict = "passed" if out["passed"] else "rejected"
    print(f"{out['policy']} {'+' if out['direction'] > 0 else '-'}"
          f"{out['value']:.3f} — {verdict} ({out['for']} for, {out['against']} against)")
    return 0


def cmd_form_groups(args) -> int:
    from .db import get_meta
    from .groups import assign_faith, form_groups, refresh_standing, roster
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    tick = int(get_meta(conn, "tick", "0") or 0)
    faith = assign_faith(conn)
    print(f"faith parsed from personas: {faith['named']} residents "
          f"({faith['inherited']} children inherited)")
    out = form_groups(conn, tick, seed)
    refresh_standing(conn)
    conn.commit()
    for g in out["founded"]:
        print(f"  founded {g['name']} ({g['kind']}, {g['members']} members)")
    if not out["founded"]:
        print("  nothing new to found")
    return cmd_groups(args)


def cmd_groups(args) -> int:
    from .groups import roster
    conn = dbmod.connect(args.db)
    rows = roster(conn)
    if not rows:
        print("no groups yet — run `form-groups`")
        return 0
    print(f"\n{'group':32s} {'kind':13s} {'members':>7s} {'standing':>8s}  meets")
    for r in rows:
        when = ""
        if r["meets_day"] is not None and r["meets_tick"] is not None:
            day = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"][r["meets_day"]]
            when = f"{day} {r['meets_tick'] // 2:02d}:{(r['meets_tick'] % 2) * 30:02d} " \
                   f"at {r['venue']}"
        print(f"  {r['name'][:30]:30s} {r['kind']:13s} {r['members']:7d} "
              f"{r['standing']:+8d}  {when}")
    return 0


def cmd_rebalance_jobs(args) -> int:
    from .db import get_meta
    from .jobs import fix_minor_flags, rebalance, venue_targets
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    tick = int(get_meta(conn, "tick", "0") or 0)
    minors = fix_minor_flags(conn)
    if minors:
        print(f"corrected {minors} under-18 resident(s) flagged as adults")
    before = conn.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]
    out = rebalance(conn, tick, seed)
    conn.commit()
    after = conn.execute("SELECT COUNT(*) c FROM jobs").fetchone()["c"]
    print(f"jobs {before} -> {after}   released {out['released']}, "
          f"rehired {out['rehired']}, still unemployed {out['still_unemployed']}")
    print("\nvenue                     target  staff")
    targets = venue_targets(conn)
    staff = {r["place_id"]: r["n"] for r in conn.execute(
        "SELECT place_id, COUNT(*) n FROM jobs GROUP BY place_id")}
    for row in conn.execute(
            "SELECT id, name FROM places WHERE kind != 'home' ORDER BY id"):
        print(f"  {row['name'][:24]:24s} {targets.get(row['id'], 0):6d} "
              f"{staff.get(row['id'], 0):6d}")
    return 0


def cmd_newspaper(args) -> int:
    from .db import get_meta
    from .newspaper import latest, publish_week, week_of
    conn = dbmod.connect(args.db)
    if args.week is not None:
        text = publish_week(conn, args.week - 1, get_meta(conn, "seed", "miniville"))
    else:
        row = latest(conn)
        if not row:
            tick = int(get_meta(conn, "tick", "0") or 0)
            text = publish_week(conn, week_of(tick // 48),
                                get_meta(conn, "seed", "miniville"))
        else:
            text = row["text"]
    print(text)
    return 0


def cmd_reflect(args) -> int:
    from .db import get_meta
    from .memory import reflect_all
    conn = dbmod.connect(args.db)
    tick = int(get_meta(conn, "tick", "0") or 0)
    n = reflect_all(conn, tick // 48, limit=args.limit)
    print(f"{n} resident(s) reflected")
    return 0


def cmd_backup(args) -> int:
    from .backup import backup_db, export_days
    conn = dbmod.connect(args.db)
    dest = backup_db(conn)
    n = export_days(conn)
    print(f"snapshot: {dest} (+chronicle export of {n} day(s) to export/)")
    return 0


def cmd_daily(args) -> int:
    """Advance N days, digest each, narrate via provider chain, snapshot."""
    from . import engine
    from .backup import backup_db, export_days
    from .chronicle import write_narrative
    from .db import get_meta
    from .narrator import narrate_events, spend_report
    from .timekeeper import TICKS_PER_DAY
    conn = dbmod.connect(args.db)
    seed = get_meta(conn, "seed", "miniville")
    start_day = int(get_meta(conn, "tick", "0") or 0) // TICKS_PER_DAY
    for d in range(start_day, start_day + args.days):
        print(f"=== Day {d + 1} ===")
        engine.run(conn, TICKS_PER_DAY, seed, verbose=True)
        # leave a digest file so the next agent session can write prose first
        dig_dir = Path("digest")
        dig_dir.mkdir(exist_ok=True)
        from .chronicle import day_digest
        (dig_dir / f"day-{d + 1:03d}.md").write_text(
            day_digest(conn, d), encoding="utf-8")
        if not conn.execute(
                "SELECT 1 FROM narratives WHERE day=?", (d,)).fetchone():
            print(f"(day {d + 1} has no narrative — agent can digest "
                  f"digest/day-{d + 1:03d}.md and narrate-write)")
        if not args.skip_narrate:
            lines = narrate_events(conn, d, provider=args.provider,
                                   max_calls=args.max)
            for l in lines:
                print(l)
            if args.write and lines:
                prose = "\n".join(l for l in lines)
                write_narrative(conn, d, prose, source=f"narrate-{args.provider}")
                print(f"(narrative stored for day {d + 1})")
            print(spend_report(conn))
    snap = backup_db(conn)
    export_days(conn)
    print(f"backup: {snap}")
    return 0


def cmd_shock(args) -> int:
    from . import shocks
    conn = dbmod.connect(args.db)
    seed = dbmod.get_meta(conn, "seed", "miniville")
    out = shocks.inject(conn, args.kind, args.venue, seed or "miniville",
                        day=None if args.day is None else args.day - 1,
                        days=args.days)
    print(out["message"])
    return 0 if out["ok"] else 1


def cmd_shocks(args) -> int:
    from . import shocks
    from .seasons import fmt_date
    conn = dbmod.connect(args.db)
    rows = shocks.list_shocks(conn)
    if not rows:
        print("no shocks on record")
        return 0
    for r in rows:
        detail = json.loads(r["detail"] or "{}")
        reopen = (f"reopens day {detail['reopen_day'] + 1}"
                  if detail.get("reopen_day") is not None else "")
        state = "applied" if r["applied"] else "scheduled"
        print(f"#{r['id']:<3} {r['kind']:<8} {r['venue'] or '?':<28} "
              f"day {r['day'] + 1:<4} {fmt_date(r['day']):<14} {state:<9} {reopen}")
    return 0


def cmd_serve(args) -> int:
    from .ui.server import serve
    serve(args.db, args.host, args.port, getattr(args, "live_step", 0.0))
    return 0


def cmd_tv(args) -> int:
    from . import tv
    conn = dbmod.connect(args.db)
    snap = tv.tv_director_snapshot(conn, max_movers=args.movers)
    sky = snap["sky"]
    v = snap["vitality"]
    print(f"=== Miniville 10-Foot TV Director Feed ({snap['date']} · {snap['time']} · {sky['label']}) ===")
    print(f"Pop {v['population']} ({v['awake']} awake, {v['employed']} employed) · Treasury ${v['treasury_dollars']:,} · Active Movers: {v['active_movers']}")
    sr = snap.get("spotlight_resident")
    if sr:
        amb_str = f" · Ambition: {sr['ambition']['label']} ({sr['ambition']['progress_pct']}%)" if sr.get("ambition") else ""
        pet_str = f" · Pet: {sr['pet']}" if sr.get("pet") else ""
        print(f"Spotlight Resident: {sr['name']} ({sr['archetype']}, {sr['occupation']}) @ {sr['place_name']} [{sr['activity']}]{amb_str}{pet_str}")
    sv = snap.get("spotlight_venue")
    if sv:
        print(f"Spotlight Venue:    {sv['name']} ({sv['district']}) — {sv['inside']} inside")
    print("Featured Movers:")
    for m in snap["movers"][:8]:
        print(f"  → {m['name']} ({m['activity']}): {m['from_label']} ➔ {m['to_label']}")
    if snap["stories"]:
        print("Today's Stories (newsworthiness):")
        for sc in snap["stories"]:
            flag = "BREAKING " if sc["breaking"] else ""
            print(f"  [{sc['score']:>3}] {flag}{sc['category']}: {sc['headline']}")
    rc = snap.get("recap")
    if rc and rc["stories"]:
        print(f"Previously in Miniville ({rc['date']}):")
        for st in rc["stories"]:
            print(f"  · {st['category']}: {st['text']}")
    return 0


def cmd_weather(args) -> int:
    from . import weather
    conn = dbmod.connect(args.db)
    cur = weather.today(conn)
    print(f"Today (day {cur['day'] + 1}): {cur['icon']} {cur['label']} ({cur['temp_f']}°F, severity {cur['severity']})")
    hist = weather.recent(conn, limit=args.limit)
    if hist:
        print(f"\n{'day':>5} {'temp':>6} {'severity':>8}  condition")
        for r in hist:
            print(f"{r['day'] + 1:>5} {r['temp_f']:>4}°F {r['severity']:>8}  {r['icon']} {r['label']}")
    return 0


def cmd_festivals(args) -> int:
    from . import festivals
    from .timekeeper import day_of
    conn = dbmod.connect(args.db)
    tick = int(dbmod.get_meta(conn, "tick", "0") or 0)
    active = festivals.active_festival(conn, day_of(tick))
    if active:
        print(f"Active: {active['name']} at {active.get('venue_name') or 'town'} — {active['weather_note']}")
    rows = festivals.list_festivals(conn, limit=args.limit)
    if not rows:
        print("no festivals recorded yet")
        return 0
    print(f"{'year':>4} {'season':<7} {'name':<28} {'status':<7} {'att':>4} {'rev':>8}  winner")
    for r in rows:
        win = r.get("winner_agent_name") or "-"
        print(f"{r['year']:>4} {r['season']:<7} {r['name'][:26]:<28} {r['status']:<7} "
              f"{r['attendance_count']:>4} ${r['revenue_cents']/100:>6,.0f}  {win}")
    return 0


def cmd_museum(args) -> int:
    from . import museum
    conn = dbmod.connect(args.db)
    summ = museum.museum_summary(conn)
    print(
        f"Miniville Museum: {summ['total_exhibits']} exhibits · "
        f"{summ['total_visitors']} total visitors ({summ['today_visitors']} today) · "
        f"${summ['total_donations_cents']/100:,.2f} donations"
    )
    exhibits = museum.list_exhibits(conn, limit=args.limit)
    if not exhibits:
        print("no exhibits curated yet")
        return 0
    print(f"\n{'day':>5} {'category':<12} {'vis':>5}  {'title':<36} subject")
    for ex in exhibits:
        subj = ex.get("subject_name") or ex.get("donor_name") or "-"
        star = "* " if ex.get("featured") else "  "
        print(f"{ex['day_curated'] + 1:>5} {ex['category']:<12} {ex['visitors_count']:>5}  "
              f"{star}{ex['title'][:34]:<34} {subj}")
    return 0


def cmd_cpi(args) -> int:
    from . import market
    from .timekeeper import day_of
    conn = dbmod.connect(args.db)
    tick = int(dbmod.get_meta(conn, "tick", "0") or 0)
    cur = market.get_market_day(conn, day_of(tick))
    if cur:
        print(
            f"Today (day {cur['day'] + 1}): CPI {cur['cpi_index']:.1f} · "
            f"food {cur['food_mult']:.2f}x · dining {cur['dining_mult']:.2f}x · "
            f"goods {cur['goods_mult']:.2f}x · leisure {cur['leisure_mult']:.2f}x "
            f"({cur['driver_note']})"
        )
    hist = market.market_history(conn, days=args.days)
    if not hist:
        print("no market history recorded yet")
        return 0
    print(f"\n{'day':>5} {'CPI':>6} {'food':>6} {'dining':>7} {'goods':>6} {'leisure':>8}  driver")
    for r in hist:
        print(f"{r['day'] + 1:>5} {r['cpi_index']:>6.1f} {r['food_mult']:>6.2f} "
              f"{r['dining_mult']:>7.2f} {r['goods_mult']:>6.2f} {r['leisure_mult']:>8.2f}  {r['driver_note']}")
    return 0


def cmd_transit(args) -> int:
    from . import transit
    conn = dbmod.connect(args.db)
    summ = transit.transit_summary(conn, days=args.days)
    print(
        f"Miniville Bus Loop: {summ['total_rides']:,} total rides "
        f"({summ['total_storm_rides']:,} storm/rain) · "
        f"${summ['total_revenue_cents']/100:,.2f} fares · "
        f"{summ['avg_on_time_pct']:.1f}% avg on-time"
    )
    hist = summ["history"]
    if not hist:
        print("no transit days recorded yet")
        return 0
    print(f"\n{'day':>5} {'rides':>6} {'storm':>6} {'on_time':>8} {'fares':>8}  top_route")
    for r in hist:
        print(
            f"{r['day'] + 1:>5} {r['total_rides']:>6} {r['storm_rides']:>6} "
            f"{r['on_time_pct']:>7.1f}% ${r['fare_revenue_cents']/100:>6,.2f}  {r['top_route']}"
        )
    return 0


def cmd_awards(args) -> int:
    from . import awards
    conn = dbmod.connect(args.db)
    summ = awards.awards_summary(conn)
    print(
        f"Town Awards & Civic Honors: {summ['total_awards']} awards · "
        f"${summ['total_stipends_cents']/100:,.2f} stipends"
    )
    rows = awards.list_awards(conn, limit=args.limit)
    if not rows:
        print("no awards conferred yet")
        return 0
    print(f"\n{'day':>5} {'season':<7} {'category':<22} {'recipient':<22} {'stipend':>8}")
    for r in rows:
        rec = r.get("recipient_name") or "-"
        print(
            f"{r['day'] + 1:>5} {r['season']:<7} {r['category'][:20]:<22} "
            f"{rec[:20]:<22} ${r['stipend_cents']/100:>6,.2f}"
        )
    return 0


def cmd_potlucks(args) -> int:
    from . import potlucks
    conn = dbmod.connect(args.db)
    summ = potlucks.potlucks_summary(conn)
    print(
        f"Community Potlucks: {summ['total_potlucks']} gatherings · "
        f"{summ['total_attendees']} attendees · "
        f"${summ['total_supply_cents']/100:,.2f} local supply kitty"
    )
    rows = potlucks.list_potlucks(conn, limit=args.limit)
    if not rows:
        print("no potlucks hosted yet")
        return 0
    print(f"\n{'day':>5} {'district':<17} {'att':>4} {'mode':<20}  theme")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['district'][:15]:<17} {r['attendees_count']:>4} "
            f"{r['weather_mode'][:18]:<20}  {r['theme']} ({r['signature_dish']})"
        )
    return 0


def cmd_expansion(args) -> int:
    from . import expansion
    conn = dbmod.connect(args.db)
    summ = expansion.expansion_summary(conn)
    print(
        f"Town Expansions: {summ['total_expansions']} projects "
        f"({summ['landmarks_built']} landmarks, {summ['wings_added']} wings) · "
        f"${summ['total_cost_cents']/100:,.2f} invested"
    )
    rows = expansion.list_expansions(conn, limit=args.limit)
    if not rows:
        print("no town expansions recorded yet")
        return 0
    print(f"\n{'day':>5} {'kind':<14} {'district':<17} {'cost':>9}  place")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['kind']:<14} {r['district'][:15]:<17} "
            f"${r['cost_cents']/100:>7,.0f}  {r['place_name']}"
        )
    return 0


def cmd_regional(args) -> int:
    from . import regional
    conn = dbmod.connect(args.db)
    summ = regional.regional_summary(conn, days=args.days)
    print(
        f"Sister Towns & Regional Trade: {summ['total_days']} days · "
        f"{summ['total_visitors']:,} visitors · "
        f"${summ['total_trade_cents']/100:,.2f} trade · "
        f"${summ['total_customs_cents']/100:,.2f} customs"
    )
    hist = summ["history"]
    if not hist:
        print("no regional days recorded yet")
        return 0
    print(f"\n{'day':>5} {'sister_town':<15} {'vis':>4} {'trade':>9}  exchange")
    for r in hist:
        print(
            f"{r['day'] + 1:>5} {r['sister_town']:<15} {r['visitors_count']:>4} "
            f"${r['trade_volume_cents']/100:>7,.2f}  {r['top_export']} <-> {r['top_import']}"
        )
    return 0


def cmd_deeds(args) -> int:
    from . import real_estate
    conn = dbmod.connect(args.db)
    summ = real_estate.real_estate_summary(conn)
    print(
        f"Real Estate Deeds: {summ['total_deeds']} deeds · "
        f"{summ['active_mortgages']} active mortgages "
        f"(${summ['total_mortgage_cents']/100:,.2f} remaining) · "
        f"max Gen {summ['max_generation']}"
    )
    rows = real_estate.list_deeds(conn, limit=args.limit)
    if not rows:
        print("no home deeds recorded yet")
        return 0
    print(f"\n{'gen':>3} {'owner':<22} {'place':<22} {'mortgage':>10}  district")
    for r in rows:
        own = r.get("owner_name") or r["surname"] or "-"
        pl = r.get("place_name") or f"#{r['place_id']}"
        print(
            f"{r['generation']:>3} {own[:20]:<22} {pl[:20]:<22} "
            f"${r['mortgage_cents']/100:>8,.2f}  {r.get('district') or '-'}"
        )
    return 0


def cmd_courts(args) -> int:
    from . import courts
    conn = dbmod.connect(args.db)
    summ = courts.courts_summary(conn)
    print(
        f"Town Courts: {summ['total_cases']} cases ({summ['settlements']} settlements) · "
        f"${summ['total_restitution_cents']/100:,.2f} restitution · "
        f"${summ['total_fines_cents']/100:,.2f} fines"
    )
    rows = courts.list_cases(conn, limit=args.limit)
    if not rows:
        print("no court cases heard yet")
        return 0
    print(f"\n{'day':>5} {'kind':<22} {'verdict':<21}  summary")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['kind'][:20]:<22} {r['verdict'][:19]:<21}  {r['summary']}"
        )
    return 0


def cmd_chapters(args) -> int:
    from . import chapters
    conn = dbmod.connect(args.db)
    summ = chapters.chapters_summary(conn)
    print(
        f"Life Chapters: {summ['active_count']} active · "
        f"{summ['completed_count']} completed · {summ['closed_count']} closed"
    )
    rows = chapters.list_chapters(conn, status=args.status, limit=args.limit)
    if not rows:
        print("no life chapters recorded yet")
        return 0
    print(f"\n{'resident':<22} {'arc_type':<21} {'stg':>3} {'status':<10}  title")
    for r in rows:
        res = r.get("agent_name") or f"#{r['agent_id']}"
        print(
            f"{res[:20]:<22} {r['arc_type'][:19]:<21} "
            f"{r['stage']}/{r['max_stage']} {r['status']:<10}  {r['title']}"
        )
    return 0


def cmd_utilities(args) -> int:
    from . import utilities
    conn = dbmod.connect(args.db)
    summ = utilities.utilities_summary(conn, days=args.days)
    print(
        f"Town Utilities & Power Grid: {summ['avg_renewable_pct']:.1f}% avg renewable · "
        f"{summ['brownout_days']} brownout days · "
        f"${summ['total_maintenance_cents']/100:,.2f} maint · "
        f"${summ['total_rebate_cents']/100:,.2f} rebates"
    )
    hist = summ["history"]
    if not hist:
        print("no utility days recorded yet")
        return 0
    print(f"\n{'day':>5} {'dem_mw':>7} {'sup_mw':>7} {'ren%':>6} {'status':<10}  note")
    for r in hist:
        print(
            f"{r['day'] + 1:>5} {r['demand_mw']:>7.1f} {r['supply_mw']:>7.1f} "
            f"{r['renewable_pct']:>5.1f}% {r['grid_status']:<10}  {r['note']}"
        )
    return 0


def cmd_observatory(args) -> int:
    from . import observatory
    conn = dbmod.connect(args.db)
    summ = observatory.observatory_summary(conn)
    print(
        f"Greenhill Skywatch: {summ['total_events']} nights "
        f"({summ['clear_nights']} clear, {summ['clouded_nights']} clouded) · "
        f"{summ['total_attendees']} attendees · ${summ['total_donations_cents']/100:,.2f} donations"
    )
    rows = observatory.list_skywatch(conn, limit=args.limit)
    if not rows:
        print("no skywatch events recorded yet")
        return 0
    print(f"\n{'day':>5} {'visibility':<14} {'att':>4} {'title':<34} venue")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['visibility']:<14} {r['attendees_count']:>4} "
            f"{r['title'][:32]:<34} {r.get('place_name') or '-'}"
        )
    return 0


def cmd_cuisine(args) -> int:
    from . import cuisine
    conn = dbmod.connect(args.db)
    summ = cuisine.cuisine_summary(conn)
    print(
        f"Town Culinary Heritage: {summ['total_recipes']} recipes · "
        f"{summ['total_orders']:,} orders · ${summ['total_prizes_cents']/100:,.2f} chef bonuses"
    )
    rows = cuisine.list_recipes(conn, limit=args.limit)
    if not rows:
        print("no signature recipes debuted yet")
        return 0
    print(f"\n{'fame':>4} {'ord':>5} {'cat':<7} {'recipe':<30} venue")
    for r in rows:
        print(
            f"{r['fame_score']:>4} {r['orders_count']:>5} {r['category']:<7} "
            f"{r['name'][:28]:<30} {r.get('venue_name') or '-'}"
        )
    return 0


def cmd_music(args) -> int:
    from . import music
    conn = dbmod.connect(args.db)
    summ = music.music_summary(conn)
    print(
        f"Town Ensembles & Live Music: {summ['total_performances']} shows · "
        f"{summ['total_audience']} listeners · ${summ['total_tips_cents']/100:,.2f} tips"
    )
    rows = music.list_performances(conn, limit=args.limit)
    if not rows:
        print("no live music performances recorded yet")
        return 0
    print(f"\n{'day':>5} {'ensemble':<24} {'aud':>4} {'tips':>7}  venue")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['ensemble_name'][:22]:<24} {r['audience_count']:>4} "
            f"${r['tips_cents']/100:>5,.2f}  {r.get('place_name') or '-'}"
        )
    return 0


def cmd_relief(args) -> int:
    from . import relief
    conn = dbmod.connect(args.db)
    summ = relief.relief_summary(conn)
    print(
        f"Community Chest & Relief: {summ['total_drives']} drives · "
        f"{summ['total_recipients']} helped · ${summ['total_distributed_cents']/100:,.2f} distributed"
    )
    rows = relief.list_drives(conn, limit=args.limit)
    if not rows:
        print("no relief drives held yet")
        return 0
    print(f"\n{'day':>5} {'trigger':<16} {'don':>4} {'rec':>4} {'raised':>8}  organizer")
    for r in rows:
        print(
            f"{r['day'] + 1:>5} {r['trigger_kind']:<16} {r['donors_count']:>4} "
            f"{r['recipients_count']:>4} ${r['raised_cents']/100:>6,.2f}  {r.get('organizer_name') or '-'}"
        )
    return 0


def cmd_tabletop(args) -> int:
    from . import tabletop
    conn = dbmod.connect(args.db)
    summ = tabletop.tabletop_summary(conn)
    print(
        f"Town Tabletop League: {summ['total_matches']} matches · "
        f"{summ['total_players']} rated · {summ['tournaments']} tournaments · "
        f"${summ['total_prize_cents']/100:,.2f} prizes"
    )
    if summ["leaderboard"]:
        print("\nTop Elo:")
        for row in summ["leaderboard"][:5]:
            print(f"  {row['agent_name']:<24} {row['elo']:>4} ({row['wins']}W-{row['losses']}L-{row['draws']}D)")
    rows = tabletop.list_matches(conn, limit=args.limit)
    if not rows:
        print("no tabletop matches played yet")
        return 0
    print(f"\n{'day':>5} {'game':<12} {'stakes':<15} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['game_kind']:<12} {r['stakes_kind']:<15} {r['summary']}")
    return 0


def cmd_marina(args) -> int:
    from . import marina
    conn = dbmod.connect(args.db)
    summ = marina.marina_summary(conn)
    print(
        f"Lakeshore Anglers' Club & Regattas: {summ['completed_events']} completed · "
        f"{summ['weather_holds']} weather holds · ${summ['total_dock_fees_cents']/100:,.2f} fees · "
        f"${summ['total_prize_cents']/100:,.2f} prizes"
    )
    if summ["biggest_catch"]:
        bc = summ["biggest_catch"]
        print(f"Biggest Catch: {bc['record_value']} lb {bc['record_label']} by {bc['winner_name']} (day {bc['day']+1})")
    rows = marina.list_events(conn, limit=args.limit)
    if not rows:
        print("no marina events yet")
        return 0
    print(f"\n{'day':>5} {'kind':<17} {'status':<13} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['kind']:<17} {r['status']:<13} {r['summary']}")
    return 0


def cmd_botany(args) -> int:
    from . import botany
    conn = dbmod.connect(args.db)
    summ = botany.botany_summary(conn)
    print(
        f"Botanical Conservatory & Apiary: {summ['total_events']} events · "
        f"{summ['total_jars_sold']} jars/bundles sold · "
        f"${summ['total_revenue_cents']/100:,.2f} revenue · "
        f"avg hive health {summ['avg_hive_health']}%"
    )
    rows = botany.list_events(conn, limit=args.limit)
    if not rows:
        print("no conservatory or apiary events yet")
        return 0
    print(f"\n{'day':>5} {'kind':<17} {'sold':>5} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['event_kind']:<17} {r['jars_sold']:>5} {r['summary']}")
    return 0


def cmd_postcards(args) -> int:
    from . import postcards
    conn = dbmod.connect(args.db)
    summ = postcards.postcards_summary(conn)
    print(
        f"Town Darkroom & Postcard Press: {summ['total_series']} series · "
        f"{summ['total_prints_sold']} prints sold · "
        f"${summ['total_revenue_cents']/100:,.2f} revenue · "
        f"{summ['gazette_features']} Gazette features"
    )
    rows = postcards.list_postcards(conn, limit=args.limit)
    if not rows:
        print("no postcard series published yet")
        return 0
    print(f"\n{'day':>5} {'subject':<16} {'sold':>5} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['subject_kind']:<16} {r['prints_sold']:>5} {r['summary']}")
    return 0


def cmd_ceramics(args) -> int:
    from . import ceramics
    conn = dbmod.connect(args.db)
    summ = ceramics.ceramics_summary(conn)
    print(
        f"Pottery Kiln & Ceramics Studio: {summ['total_firings']} firings · "
        f"{summ['cracks']} cracks · {summ['total_pieces_sold']} pieces sold · "
        f"${summ['total_revenue_cents']/100:,.2f} revenue"
    )
    rows = ceramics.list_firings(conn, limit=args.limit)
    if not rows:
        print("no kiln firings yet")
        return 0
    print(f"\n{'day':>5} {'outcome':<13} {'sold':>5} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['outcome']:<13} {r['pieces_sold']:>5} {r['summary']}")
    return 0


def cmd_birding(args) -> int:
    from . import birding
    conn = dbmod.connect(args.db)
    summ = birding.birding_summary(conn)
    print(
        f"Audubon Birding Circle: {summ['total_walks']} walks · "
        f"{summ['rare_sightings']} rare sightings · "
        f"{summ['total_species_logged']} species logged · "
        f"${summ['total_tips_cents']/100:,.2f} guide tips"
    )
    rows = birding.list_walks(conn, limit=args.limit)
    if not rows:
        print("no birding walks yet")
        return 0
    print(f"\n{'day':>5} {'mode':<12} {'rare':<5} summary")
    for r in rows:
        flag = "YES" if r["is_rare"] else "-"
        print(f"{r['day'] + 1:>5} {r['mode']:<12} {flag:<5} {r['summary']}")
    return 0


def cmd_quilt(args) -> int:
    from . import quilt
    conn = dbmod.connect(args.db)
    summ = quilt.quilt_summary(conn)
    print(
        f"Community Quilt Bee: {summ['total_bees']} quilts · "
        f"{summ['total_stitchers']} stitchers · "
        f"${summ['total_fabric_kitty_cents']/100:,.2f} fabric kitty"
    )
    rows = quilt.list_bees(conn, limit=args.limit)
    if not rows:
        print("no quilt bees held yet")
        return 0
    print(f"\n{'day':>5} {'pattern':<22} {'occasion':<15} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['pattern'][:21]:<22} {r['occasion']:<15} {r['summary']}")
    return 0


def cmd_cinema(args) -> int:
    from . import cinema
    conn = dbmod.connect(args.db)
    summ = cinema.cinema_summary(conn)
    print(
        f"Classic Film Society: {summ['total_screenings']} screenings · "
        f"{summ['outdoor_count']} outdoor · {summ['total_attendees']} viewers · "
        f"${summ['total_tickets_cents']/100:,.2f} concessions"
    )
    rows = cinema.list_screenings(conn, limit=args.limit)
    if not rows:
        print("no screenings held yet")
        return 0
    print(f"\n{'day':>5} {'mode':<15} {'view':>4} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['mode']:<15} {r['attendees_count']:>4} {r['summary']}")
    return 0


def cmd_fermentation(args) -> int:
    from . import fermentation
    conn = dbmod.connect(args.db)
    summ = fermentation.fermentation_summary(conn)
    print(
        f"Cider Press & Fermentation Cellar: {summ['total_batches']} batches · "
        f"{summ['total_jars_sold']} jars sold · "
        f"${summ['total_revenue_cents']/100:,.2f} revenue"
    )
    rows = fermentation.list_batches(conn, limit=args.limit)
    if not rows:
        print("no cellar batches yet")
        return 0
    print(f"\n{'day':>5} {'kind':<10} {'sold':>5} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['batch_kind']:<10} {r['jars_sold']:>5} {r['summary']}")
    return 0


def cmd_lanterns(args) -> int:
    from . import lanterns
    conn = dbmod.connect(args.db)
    summ = lanterns.lanterns_summary(conn)
    print(
        f"River Lantern Vigils: {summ['total_vigils']} vigils · "
        f"{summ['total_lanterns']} lanterns launched · "
        f"${summ['total_craft_fee_cents']/100:,.2f} craft supplies"
    )
    rows = lanterns.list_vigils(conn, limit=args.limit)
    if not rows:
        print("no lantern vigils held yet")
        return 0
    print(f"\n{'day':>5} {'occasion':<18} {'lnt':>4} summary")
    for r in rows:
        print(f"{r['day'] + 1:>5} {r['occasion']:<18} {r['lanterns_count']:>4} {r['summary']}")
    return 0


def cmd_community_life(args) -> int:
    from . import (
        baking, bandstand, birding, bookbindery, botany, ceramics, cinema,
        fermentation, ice_rink, kite_club, lanterns, marina, postcards,
        quilt, repair_cafe, seed_library, stargazing, tabletop,
        trivia_night, vinyl_swap,
    )
    conn = dbmod.connect(args.db)
    print("Miniville Community Life Digest (v0.71-v1.00 — 20 clubs)")
    print(f"  Tabletop League : {tabletop.tabletop_summary(conn)['total_matches']} matches")
    print(f"  Marina Club     : {marina.marina_summary(conn)['completed_events']} completed / {marina.marina_summary(conn)['weather_holds']} holds")
    print(f"  Botany & Apiary : {botany.botany_summary(conn)['total_events']} events / {botany.botany_summary(conn)['total_jars_sold']} jars")
    print(f"  Postcard Press  : {postcards.postcards_summary(conn)['total_series']} series / {postcards.postcards_summary(conn)['total_prints_sold']} prints")
    print(f"  Ceramics Kiln   : {ceramics.ceramics_summary(conn)['total_firings']} firings / {ceramics.ceramics_summary(conn)['total_pieces_sold']} pieces")
    print(f"  Birding Circle  : {birding.birding_summary(conn)['total_walks']} walks / {birding.birding_summary(conn)['rare_sightings']} rare")
    print(f"  Quilt Bee       : {quilt.quilt_summary(conn)['total_bees']} quilts")
    print(f"  Film Society    : {cinema.cinema_summary(conn)['total_screenings']} screenings")
    print(f"  Cellar & Cider  : {fermentation.fermentation_summary(conn)['total_batches']} batches / {fermentation.fermentation_summary(conn)['total_jars_sold']} jars")
    print(f"  Lantern Vigils  : {lanterns.lanterns_summary(conn)['total_vigils']} vigils / {lanterns.lanterns_summary(conn)['total_lanterns']} lanterns")
    print(f"  Bakery Co-op    : {baking.baking_summary(conn)['total_swaps']} swaps / {baking.baking_summary(conn)['total_loaves_sold']} loaves")
    print(f"  Brass Bandstand : {bandstand.bandstand_summary(conn)['total_concerts']} concerts / {bandstand.bandstand_summary(conn)['total_audience']} listeners")
    print(f"  Repair Cafe     : {repair_cafe.repair_cafe_summary(conn)['total_sessions']} nights / {repair_cafe.repair_cafe_summary(conn)['total_items_repaired']} items")
    print(f"  Bookbindery     : {bookbindery.bookbindery_summary(conn)['total_editions']} editions / {bookbindery.bookbindery_summary(conn)['total_copies_sold']} copies")
    print(f"  Ice Rink        : {ice_rink.ice_rink_summary(conn)['total_sessions']} nights / {ice_rink.ice_rink_summary(conn)['pond_ice_count']} pond ice")
    print(f"  Seed Library    : {seed_library.seed_library_summary(conn)['total_swaps']} swaps / {seed_library.seed_library_summary(conn)['total_packets_shared']} packets")
    print(f"  Kite Club       : {kite_club.kite_club_summary(conn)['total_meets']} meets / {kite_club.kite_club_summary(conn)['outdoor_count']} outdoor")
    print(f"  Vinyl Swap      : {vinyl_swap.vinyl_swap_summary(conn)['total_swaps']} swaps / {vinyl_swap.vinyl_swap_summary(conn)['total_records_sold']} LPs")
    print(f"  Stargazing      : {stargazing.stargazing_summary(conn)['total_nights']} nights / {stargazing.stargazing_summary(conn)['telescope_count']} telescope")
    print(f"  Trivia Night    : {trivia_night.trivia_night_summary(conn)['total_nights']} nights / {trivia_night.trivia_night_summary(conn)['total_players']} players")
    return 0


def cmd_baking(args) -> int:
    from . import baking
    conn = dbmod.connect(args.db)
    summ = baking.baking_summary(conn)
    print(f"Sourdough Bakery Co-op: {summ['total_swaps']} swaps · {summ['total_loaves_sold']} loaves · ${summ['total_revenue_cents']/100:,.2f}")
    for r in baking.list_swaps(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_bandstand(args) -> int:
    from . import bandstand
    conn = dbmod.connect(args.db)
    summ = bandstand.bandstand_summary(conn)
    print(f"Brass Bandstand: {summ['total_concerts']} concerts ({summ['outdoor_count']} outdoor) · {summ['total_audience']} listeners · ${summ['total_tips_cents']/100:,.2f} tips")
    for r in bandstand.list_concerts(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_repair_cafe(args) -> int:
    from . import repair_cafe
    conn = dbmod.connect(args.db)
    summ = repair_cafe.repair_cafe_summary(conn)
    print(f"Fix-It Repair Cafe: {summ['total_sessions']} nights · {summ['total_items_repaired']} items mended · ${summ['total_parts_fee_cents']/100:,.2f} parts")
    for r in repair_cafe.list_sessions(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_bookbindery(args) -> int:
    from . import bookbindery
    conn = dbmod.connect(args.db)
    summ = bookbindery.bookbindery_summary(conn)
    print(f"Bookbindery & Zine Press: {summ['total_editions']} editions · {summ['total_copies_sold']} copies · ${summ['total_revenue_cents']/100:,.2f}")
    for r in bookbindery.list_editions(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_ice_rink(args) -> int:
    from . import ice_rink
    conn = dbmod.connect(args.db)
    summ = ice_rink.ice_rink_summary(conn)
    print(f"Pond Skate & Roller Social: {summ['total_sessions']} nights ({summ['pond_ice_count']} pond ice) · {summ['total_skaters']} skaters · ${summ['total_tips_cents']/100:,.2f} tips")
    for r in ice_rink.list_sessions(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_seed_library(args) -> int:
    from . import seed_library
    conn = dbmod.connect(args.db)
    summ = seed_library.seed_library_summary(conn)
    print(f"Heirloom Seed Library: {summ['total_swaps']} swaps · {summ['total_packets_shared']} packets · ${summ['total_fees_cents']/100:,.2f} fees")
    for r in seed_library.list_swaps(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_kite_club(args) -> int:
    from . import kite_club
    conn = dbmod.connect(args.db)
    summ = kite_club.kite_club_summary(conn)
    print(f"Meadow Kite Flyers: {summ['total_meets']} meets ({summ['outdoor_count']} outdoor) · {summ['total_flyers']} flyers · ${summ['total_revenue_cents']/100:,.2f}")
    for r in kite_club.list_meets(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_vinyl_swap(args) -> int:
    from . import vinyl_swap
    conn = dbmod.connect(args.db)
    summ = vinyl_swap.vinyl_swap_summary(conn)
    print(f"Vinyl Record Swap: {summ['total_swaps']} swaps · {summ['total_records_sold']} LPs · ${summ['total_revenue_cents']/100:,.2f}")
    for r in vinyl_swap.list_swaps(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_stargazing(args) -> int:
    from . import stargazing
    conn = dbmod.connect(args.db)
    summ = stargazing.stargazing_summary(conn)
    print(f"Rooftop Stargazing: {summ['total_nights']} nights ({summ['telescope_count']} telescope) · {summ['total_viewers']} viewers · ${summ['total_tips_cents']/100:,.2f} tips")
    for r in stargazing.list_nights(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_trivia_night(args) -> int:
    from . import trivia_night
    conn = dbmod.connect(args.db)
    summ = trivia_night.trivia_night_summary(conn)
    print(f"Town Trivia Night: {summ['total_nights']} nights · {summ['total_players']} players · ${summ['total_pot_cents']/100:,.2f} pots")
    for r in trivia_night.list_nights(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_community_calendar(args) -> int:
    from . import community_calendar
    conn = dbmod.connect(args.db)
    cal = community_calendar.unified_timeline(conn, limit=args.limit, club=args.club)
    label = f"club={cal['filter_club']}" if cal["filter_club"] else f"all {cal['total_clubs']} clubs"
    print(f"Community Calendar ({label}, showing {cal['count']}):")
    for ev in cal["events"]:
        print(f"  day {ev['day'] + 1:4d} {ev['icon']} {ev['label']}: {ev['summary']}")
    return 0


def cmd_relations(args) -> int:
    from . import coalitions, gossip, household_ties, reconciliation, social_graph, trust_ledger
    conn = dbmod.connect(args.db)
    sg = social_graph.social_graph_summary(conn)
    tr = trust_ledger.trust_summary(conn)
    co = coalitions.coalitions_summary(conn)
    gs = gossip.gossip_summary(conn)
    rc = reconciliation.reconciliation_summary(conn)
    hh = household_ties.household_cohesion_summary(conn)
    print(f"Social Graph : {sg['total_edges']} edges · {sg['total_introductions']} mutual introductions")
    print(f"Trust Ledger : {tr['total_pairs']} pairs · avg trust {tr['avg_trust']} · {tr['active_grudges']} active grudges")
    print(f"Coalitions   : {co['total_cliques']} circles (largest: {co['largest_size']})")
    print(f"Gossip       : {gs['total_items']} items ({gs['positive_items']} pos / {gs['negative_items']} neg) · {gs['total_reach']} reach")
    from . import neighbor_aid
    ma = neighbor_aid.mutual_aid_summary(conn)
    print(f"Truces       : {rc['total_truces']} mediated ({rc['total_grudge_reduced']} grudge reduced)")
    print(f"HH Alliances : {hh['total_alliances']} cross-household alliances (strongest: {hh['strongest_links']} ties)")
    from . import clique_rivalry
    cr = clique_rivalry.clique_rivalry_summary(conn)
    print(f"Mutual Aid   : {ma['total_transfers']} gifts (${ma['total_cents']/100:,.2f})")
    print(f"Rivalries    : {cr['total_rivalries']} inter-clique pairs (peak grudge: {cr['peak_grudge']})")
    for cl in co["cliques"][:args.limit]:
        print(f"  - {cl['summary']}")
    return 0


def cmd_gossip(args) -> int:
    from . import gossip
    conn = dbmod.connect(args.db)
    summ = gossip.gossip_summary(conn)
    print(f"Clique Gossip: {summ['total_items']} items ({summ['positive_items']} pos / {summ['negative_items']} neg) · {summ['total_reach']} reach")
    for r in gossip.list_gossip(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_reconciliation(args) -> int:
    from . import reconciliation
    conn = dbmod.connect(args.db)
    summ = reconciliation.reconciliation_summary(conn)
    print(f"Reconciliation Truces: {summ['total_truces']} · {summ['total_grudge_reduced']} grudge reduced")
    for r in reconciliation.list_truces(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_alliances(args) -> int:
    from . import household_ties
    conn = dbmod.connect(args.db)
    summ = household_ties.household_cohesion_summary(conn)
    print(f"Cross-Household Alliances: {summ['total_alliances']} (strongest: {summ['strongest_links']} ties)")
    for r in household_ties.list_alliances(conn, limit=args.limit):
        print(f"  - {r['summary']}")
    return 0


def cmd_mutual_aid(args) -> int:
    from . import neighbor_aid
    conn = dbmod.connect(args.db)
    summ = neighbor_aid.mutual_aid_summary(conn)
    print(f"Mutual Aid Fund: {summ['total_transfers']} transfers · ${summ['total_cents']/100:,.2f}")
    for r in neighbor_aid.list_mutual_aid(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_storylines(args) -> int:
    from . import relation_alerts
    conn = dbmod.connect(args.db)
    st = relation_alerts.relation_storylines(conn)
    print("Active Relational Storylines:")
    for line in st["headlines"]:
        print(f"  - {line}")
    if not st["headlines"]:
        print("  (none yet)")
    return 0


def cmd_clique_rivalries(args) -> int:
    from . import clique_rivalry
    conn = dbmod.connect(args.db)
    summ = clique_rivalry.clique_rivalry_summary(conn)
    print(f"Inter-Clique Rivalries: {summ['total_rivalries']} (peak grudge: {summ['peak_grudge']})")
    for r in clique_rivalry.list_clique_rivalries(conn, limit=args.limit):
        print(f"  - {r['summary']}")
    return 0


def cmd_relation_dossier(args) -> int:
    from . import trust_profile
    conn = dbmod.connect(args.db)
    dos = trust_profile.resident_dossier(conn, args.agent_id, limit=args.limit)
    if dos is None:
        print(f"Agent {args.agent_id} not found.")
        return 1
    print(f"Dossier: {dos['agent']['name']} (standing {dos['agent']['standing']})")
    print(f"  Circles: {', '.join(c['name'] for c in dos['cliques']) or 'none'}")
    allies = ", ".join(f"{x['name']} ({x['trust']:.0f})" for x in dos["trusted_by_agent"]) or "none"
    grudges = ", ".join(f"{x['direction']} {x['other_name']} ({x['grudge']:.0f})" for x in dos["active_grudges"]) or "none"
    print(f"  Trusted allies: {allies}")
    print(f"  Active grudges: {grudges}")
    rep = dos.get("gossip_reputation") or {}
    if rep:
        print(f"  Gossip rep: +{rep.get('positive', 0)} / -{rep.get('negative', 0)} (net {rep.get('net', 0):+d})")
    cg_n = len(dos.get("civic_guarantees") or [])
    ct_n = len(dos.get("court_history") or [])
    if cg_n or ct_n:
        print(f"  Civic/Court: {cg_n} guarantee(s), {ct_n} court case(s)")
    return 0


def cmd_relation_health(args) -> int:
    from . import relation_health, trust_history
    conn = dbmod.connect(args.db)
    m = relation_health.social_health_metrics(conn)
    h = trust_history.history_summary(conn, limit=args.limit)
    print(f"Social Health: cohesion {m['cohesion_score']}/100 · avg trust {m['avg_trust']} · grudges {m['grudge_pairs']} ({m['grudge_ratio']:.1%})")
    print(f"  Cliques: {m['clique_count']} ({m['clique_coverage']:.1%} adult coverage) · Polarization: {m['polarization_index']}")
    print(f"  DB rows: {m['table_rows']}")
    print(f"  History: {h['days_recorded']} days logged (delta cohesion: {h['delta_cohesion']:+.1f})")
    return 0


def cmd_relation_export(args) -> int:
    import json
    from . import relation_export
    conn = dbmod.connect(args.db)
    if args.out:
        dest = relation_export.write_relation_snapshot(conn, args.out, limit=args.limit)
        print(f"Wrote relational snapshot to {dest}")
    else:
        print(json.dumps(relation_export.build_relation_snapshot(conn, limit=args.limit), indent=2))
    return 0


def cmd_social_pillars(args) -> int:
    from . import social_influence
    conn = dbmod.connect(args.db)
    pillars = social_influence.top_social_pillars(conn, limit=args.limit)
    print(f"Top Social Pillars ({len(pillars)}):")
    for p in pillars:
        print(f"  - {p['name']}: score {p['social_capital']} (trust:{p['trusted_by_count']} truces:{p['truces_mediated']} aid:{p['aid_given_count']})")
    return 0


def cmd_clique_gatherings(args) -> int:
    from . import clique_events
    conn = dbmod.connect(args.db)
    summ = clique_events.clique_gatherings_summary(conn)
    print(f"Clique Gatherings: {summ['total_gatherings']} events · {summ['total_attendees']} attendees")
    for r in clique_events.list_clique_gatherings(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_household_gifts(args) -> int:
    from . import household_gifts
    conn = dbmod.connect(args.db)
    summ = household_gifts.household_gifts_summary(conn)
    print(f"Household Alliance Gifts: {summ['total_gifts']} gifts · ${summ['total_cents']/100:,.2f}")
    for r in household_gifts.list_household_gifts(conn, limit=args.limit):
        print(f"  day {r['day'] + 1}: {r['summary']}")
    return 0


def cmd_relation_indexes(args) -> int:
    from . import relation_indexes
    conn = dbmod.connect(args.db)
    res = relation_indexes.ensure_relation_indexes(conn)
    conn.commit()
    print(f"Relational Indexes: {res['applied']}/{res['checked']} applied (skipped: {res['skipped']})")
    return 0


def cmd_household_solidarity(args) -> int:
    from . import household_solidarity
    conn = dbmod.connect(args.db)
    items = household_solidarity.household_solidarity_ranking(conn, limit=args.limit)
    print(f"Household Solidarity ({len(items)} multi-member homes):")
    for h in items:
        print(f"  - {h['household_name']}: score {h['solidarity_score']} (aff:{h['avg_affinity']} trust:{h['avg_trust']} grudge:{h['avg_grudge']})")
    return 0


def cmd_relation_digest(args) -> int:
    from . import relation_digest
    conn = dbmod.connect(args.db)
    print(relation_digest.format_relation_digest(relation_digest.build_relation_digest(conn)))
    return 0


def cmd_trust_asymmetries(args) -> int:
    from . import trust_reciprocity
    conn = dbmod.connect(args.db)
    gaps = trust_reciprocity.find_trust_asymmetries(conn, limit=args.limit)
    print(f"Trust Asymmetries ({len(gaps)}):")
    for g in gaps:
        print(f"  - {g['summary']}")
    return 0


def cmd_relation_audit(args) -> int:
    from . import relation_audit
    conn = dbmod.connect(args.db)
    res = relation_audit.audit_relations(conn)
    status = "OK" if res["ok"] else "ISSUES FOUND"
    print(f"Relational Audit: {status}")
    for k, v in res["issues"].items():
        print(f"  - {k}: {v}")
    return 0 if res["ok"] else 1


def cmd_relation_bench(args) -> int:
    from . import relation_benchmark
    conn = dbmod.connect(args.db)
    res = relation_benchmark.run_relation_benchmark(conn)
    print(f"Relational Query Latency: {res['total_ms']} ms total")
    for k, v in res["timings_ms"].items():
        print(f"  - {k}: {v} ms")
    return 0


def cmd_gossip_pulse(args) -> int:
    from . import gossip_pulse
    conn = dbmod.connect(args.db)
    pulse = gossip_pulse.gossip_reputation_pulse(conn, limit=args.limit)
    print(f"Gossip Reputation Pulse ({len(pulse)} residents):")
    for r in pulse:
        print(f"  - {r['name']} [{r['tone']}]: {r['mentions']} mentions (+{r['positive_count']}/-{r['negative_count']}, net {r['net_sentiment']:+d}, reach {r['total_reach']})")
    return 0


def cmd_social_brokers(args) -> int:
    from . import social_brokers
    conn = dbmod.connect(args.db)
    brokers = social_brokers.top_social_brokers(conn, limit=args.limit)
    print(f"Cross-Clique Bridge Brokers ({len(brokers)}):")
    for b in brokers:
        print(f"  - {b['name']}: {b['cliques_connected']} cliques · {b['warm_contacts']} contacts (avg trust {b['avg_bridge_trust']})")
    return 0


def cmd_clique_morale(args) -> int:
    from . import clique_morale
    conn = dbmod.connect(args.db)
    cliques = clique_morale.clique_morale_snapshot(conn, limit=args.limit)
    print(f"Clique Morale Snapshot ({len(cliques)} circles):")
    for cl in cliques:
        print(f"  - {cl['name']} (size {cl['size']}): morale {cl['morale_score']} (trust:{cl['avg_trust']} social:{cl['avg_social']} grudge:{cl['avg_grudge']})")
    return 0


def cmd_bond_milestones(args) -> int:
    from . import trust_milestones
    conn = dbmod.connect(args.db)
    items = trust_milestones.list_bond_milestones(conn, limit=args.limit)
    print(f"Mutual High-Trust Bond Milestones ({len(items)}):")
    for m in items:
        print(f"  day {m['day'] + 1}: {m['summary']}")
    return 0


def cmd_active_alliances(args) -> int:
    from . import household_visitors
    conn = dbmod.connect(args.db)
    items = household_visitors.list_active_alliances(conn, limit=args.limit)
    print(f"Active Household Alliances ({len(items)}):")
    for a in items:
        print(f"  - {a['hh_a_name']} <-> {a['hh_b_name']}: {a['bridge_links']} bridges · avg aff {a['avg_affinity']} · {a['gifts_exchanged']} gifts")
    return 0


def cmd_relation_doctor(args) -> int:
    from . import relation_doctor
    conn = dbmod.connect(args.db)
    res = relation_doctor.run_relation_doctor(conn, apply_indexes=True)
    conn.commit()
    print(f"Relation Doctor: {'OK' if res['ok'] else 'ISSUES FOUND'}")
    print(f"  Indexes: {res['indexes']['applied']}/{res['indexes']['checked']} applied")
    print(f"  Latency: {res['benchmark']['total_ms']} ms total")
    print(f"  Trend  : {res['trend']['trend']} (samples={res['trend']['samples']})")
    return 0 if res["ok"] else 1


def cmd_relation_feed(args) -> int:
    from . import relation_alerts_feed
    conn = dbmod.connect(args.db)
    items = relation_alerts_feed.recent_relational_events(conn, limit=args.limit)
    print(f"Recent Relational Events ({len(items)}):")
    for ev in items:
        print(f"  day {ev['day'] + 1} [{ev['kind']}]: {ev['data']}")
    return 0


def cmd_relation_stats(args) -> int:
    from . import relation_stats
    conn = dbmod.connect(args.db)
    res = relation_stats.relational_table_counts(conn)
    print(f"Relational Tables ({res['total_rows']} total rows):")
    for tbl, cnt in res["tables"].items():
        print(f"  - {tbl}: {cnt}")
    return 0


def cmd_relation_reasons(args) -> int:
    from . import trust_reasons
    conn = dbmod.connect(args.db)
    rows = trust_reasons.top_trust_reasons(conn, limit=args.limit)
    if not rows:
        print("No trust_scores recorded yet.")
        return 0
    print(f"Top Trust Reasons (limit {args.limit}):")
    for r in rows:
        print(
            f"  - {r['reason']:<26} pairs={r['pair_count']:>4} "
            f"trust={r['avg_trust']:>5.1f} rel={r['avg_reliability']:>5.1f} grudge={r['avg_grudge']:>4.1f}"
        )
    return 0


def cmd_relation_leaderboard(args) -> int:
    from . import trust_leaderboard
    conn = dbmod.connect(args.db)
    lb = trust_leaderboard.trust_leaderboard(conn, limit=args.limit)
    if not lb["most_trusted"] and not lb["most_distrusted"]:
        print("No trust_scores recorded yet.")
        return 0
    print(f"Most Trusted (limit {args.limit}):")
    for r in lb["most_trusted"]:
        print(f"  - {r['name']:<22} trust={r['avg_trust']:>5.1f} rel={r['avg_reliability']:>5.1f} raters={r['raters']}")
    print(f"Highest Grudges (limit {args.limit}):")
    for r in lb["most_distrusted"]:
        print(f"  - {r['name']:<22} grudge={r['avg_grudge']:>5.1f} trust={r['avg_trust']:>5.1f} raters={r['raters']}")
    return 0


def cmd_relation_dyads(args) -> int:
    from . import trust_dyads
    conn = dbmod.connect(args.db)
    res = trust_dyads.top_mutual_dyads(conn, limit=args.limit)
    if not res["strongest_bonds"] and not res["hottest_rivalries"]:
        print("No mutual trust_scores pairs recorded yet.")
        return 0
    print(f"Strongest Mutual Bonds (limit {args.limit}):")
    for r in res["strongest_bonds"]:
        print(f"  - {r['a_name']} <-> {r['b_name']}: trust={r['mutual_trust']:>5.1f} rel={r['mutual_reliability']:>5.1f}")
    print(f"Hottest Mutual Rivalries (limit {args.limit}):")
    for r in res["hottest_rivalries"]:
        print(f"  - {r['a_name']} <-> {r['b_name']}: grudge={r['mutual_grudge']:>5.1f} trust={r['mutual_trust']:>5.1f}")
    return 0


def cmd_relation_recent(args) -> int:
    from . import trust_recent
    conn = dbmod.connect(args.db)
    rows = trust_recent.recent_trust_changes(conn, limit=args.limit, min_day=args.min_day)
    if not rows:
        print("No recent trust_scores changes matching filter.")
        return 0
    print(f"Recent Trust Changes (limit {args.limit}, min_day {args.min_day}):")
    for r in rows:
        print(
            f"  - day {r['day']:>3}: {r['a_name']} -> {r['b_name']} "
            f"[{r['reason']}] trust={r['trust']:>5.1f} grudge={r['grudge']:>4.1f}"
        )
    return 0


def cmd_relation_grudges(args) -> int:
    from . import grudge_watch
    conn = dbmod.connect(args.db)
    rows = grudge_watch.active_grudges(conn, limit=args.limit, min_grudge=args.min_grudge)
    if not rows:
        print("No active grudges matching filter.")
        return 0
    print(f"Active Grudges (limit {args.limit}, min_grudge {args.min_grudge}):")
    for r in rows:
        tag = "FEUD" if r["mutual_feud"] else "1-way"
        print(
            f"  - [{tag:<5}] {r['a_name']} -> {r['b_name']} "
            f"grudge={r['grudge']:>5.1f} trust={r['trust']:>5.1f} [{r['reason']}]"
        )
    return 0


def cmd_relation_pair(args) -> int:
    from . import trust_pair
    conn = dbmod.connect(args.db)
    res = trust_pair.inspect_pair(conn, args.a_id, args.b_id)
    print(f"Pair: {res['a_name']} (#{res['a_id']}) <-> {res['b_name']} (#{res['b_id']})")
    print(f"  mutual trust={res['mutual_trust']:.1f} · asymmetry={res['asymmetry']:.1f}")
    ab, ba = res["a_to_b"], res["b_to_a"]
    print(f"  {res['a_name']} -> {res['b_name']}: trust={ab['trust']:.1f} rel={ab['reliability']:.1f} grudge={ab['grudge']:.1f} [{ab['reason']}]")
    print(f"  {res['b_name']} -> {res['a_name']}: trust={ba['trust']:.1f} rel={ba['reliability']:.1f} grudge={ba['grudge']:.1f} [{ba['reason']}]")
    if res["relationship"]:
        rel = res["relationship"]
        print(f"  relationship: {rel['label']} · aff={rel['affinity']:.1f} fam={rel['familiarity']:.1f} interactions={rel['interactions']}")
    return 0


def cmd_relation_reliability(args) -> int:
    from . import trust_reliability
    conn = dbmod.connect(args.db)
    res = trust_reliability.reliability_rankings(conn, limit=args.limit)
    if not res["most_reliable"] and not res["least_reliable"]:
        print("No trust_scores recorded yet.")
        return 0
    print(f"Most Reliable (limit {args.limit}):")
    for r in res["most_reliable"]:
        print(f"  - {r['name']:<22} rel={r['avg_reliability']:>5.1f} trust={r['avg_trust']:>5.1f} raters={r['raters']}")
    print(f"Least Reliable (limit {args.limit}):")
    for r in res["least_reliable"]:
        print(f"  - {r['name']:<22} rel={r['avg_reliability']:>5.1f} grudge={r['avg_grudge']:>4.1f} raters={r['raters']}")
    return 0


def cmd_relation_distribution(args) -> int:
    from . import trust_distribution
    conn = dbmod.connect(args.db)
    res = trust_distribution.trust_histogram(conn)
    print(f"Trust Distribution ({res['total_pairs']} living pairs, {res['grudge_pairs']} with grudge >= 10):")
    for b in res["buckets"]:
        bar = "#" * int(round(b["share"] * 20))
        print(f"  - {b['bucket']:<8} {b['count']:>4} ({b['share'] * 100:>5.1f}%) {bar}")
    return 0


def cmd_relation_asymmetry(args) -> int:
    from . import trust_asymmetry
    conn = dbmod.connect(args.db)
    rows = trust_asymmetry.asymmetric_pairs(conn, limit=args.limit, min_gap=args.min_gap)
    if not rows:
        print("No asymmetric trust pairs matching filter.")
        return 0
    print(f"Asymmetric Trust Pairs (limit {args.limit}, min_gap {args.min_gap}):")
    for r in rows:
        print(
            f"  - {r['a_name']} ({r['a_to_b_trust']:.1f}) <-> {r['b_name']} ({r['b_to_a_trust']:.1f}) "
            f"gap={r['gap']:.1f} [more trusting: {r['more_trusting']}]"
        )
    return 0


def cmd_relation_reach(args) -> int:
    from . import trust_reach
    conn = dbmod.connect(args.db)
    rows = trust_reach.social_reach(conn, limit=args.limit, min_trust=args.min_trust)
    if not rows:
        print("No trust_scores recorded yet.")
        return 0
    print(f"Social Reach (limit {args.limit}, min_trust {args.min_trust}):")
    for r in rows:
        print(
            f"  - {r['name']:<22} allies={r['ally_count']:>3} rivals={r['rival_count']:>3} "
            f"avg_ally={r['avg_ally_trust']:>5.1f} edges={r['total_edges']}"
        )
    return 0


def cmd_relation_cohesion(args) -> int:
    from . import trust_cohesion
    conn = dbmod.connect(args.db)
    res = trust_cohesion.town_cohesion(conn)
    print(f"Town Cohesion Pulse: {res['cohesion_score']:.1f}/100 ({res['living_pairs']} living pairs)")
    print(f"  avg_trust={res['avg_trust']:.1f} · avg_reliability={res['avg_reliability']:.1f} · avg_grudge={res['avg_grudge']:.1f}")
    print(f"  high_trust={res['high_trust_share'] * 100:.1f}% · grudges={res['grudge_share'] * 100:.1f}%")
    return 0


def cmd_relation_polarity(args) -> int:
    from . import trust_polarity
    conn = dbmod.connect(args.db)
    rows = trust_polarity.polarizing_residents(conn, limit=args.limit, min_raters=args.min_raters)
    if not rows:
        print("No residents meet the min_raters threshold.")
        return 0
    print(f"Polarizing Residents (limit {args.limit}, min_raters {args.min_raters}):")
    for r in rows:
        print(
            f"  - {r['name']:<22} spread={r['spread']:>5.1f} "
            f"[{r['min_trust']:.1f}..{r['max_trust']:.1f}] avg={r['avg_trust']:>5.1f} raters={r['raters']}"
        )
    return 0


def cmd_relation_mediators(args) -> int:
    from . import trust_mediators
    conn = dbmod.connect(args.db)
    rows = trust_mediators.find_mediators(
        conn, args.a_id, args.b_id, limit=args.limit, min_trust=args.min_trust
    )
    if not rows:
        print(f"No mutual mediators found between #{args.a_id} and #{args.b_id}.")
        return 0
    print(f"Mediators for #{args.a_id} & #{args.b_id} (min_trust {args.min_trust}):")
    for r in rows:
        print(
            f"  - {r['name']:<22} bridge={r['bridge_score']:>5.1f} "
            f"(a->{r['a_trust_m']:.1f}, b->{r['b_trust_m']:.1f})"
        )
    return 0


def cmd_relation_coalitions(args) -> int:
    from . import trust_coalitions
    conn = dbmod.connect(args.db)
    rows = trust_coalitions.shared_rival_coalitions(
        conn, limit=args.limit, min_grudge=args.min_grudge
    )
    if not rows:
        print("No shared-rival coalitions above threshold.")
        return 0
    print(f"Shared-Rival Coalitions (limit {args.limit}, min_grudge {args.min_grudge}):")
    for r in rows:
        tag = " [clique pile-on]" if r.get("same_clique") else " [shared rival]"
        print(
            f"  - {r['a_name']} + {r['b_name']} vs {r['target_name']}{tag} "
            f"(combined={r['combined_grudge']:.1f}: {r['a_grudge']:.1f} + {r['b_grudge']:.1f})"
        )
    return 0


def cmd_relation_dormant(args) -> int:
    from . import trust_dormant
    conn = dbmod.connect(args.db)
    rows = trust_dormant.dormant_ties(
        conn, current_day=args.current_day, min_age_days=args.min_age_days, limit=args.limit
    )
    if not rows:
        print("No dormant trust ties matching filter.")
        return 0
    print(f"Dormant Trust Ties (limit {args.limit}, min_age_days {args.min_age_days}):")
    for r in rows:
        print(
            f"  - {r['a_name']} -> {r['b_name']}: trust={r['trust']:.1f} "
            f"idle={r['days_idle']}d (day {r['last_updated_day']}, {r['reason']})"
        )
    return 0


def cmd_relation_brief(args) -> int:
    from . import trust_brief
    conn = dbmod.connect(args.db)
    b = trust_brief.relations_brief(conn, limit=args.limit)
    coh = b["cohesion"]
    print(f"Relations Brief (limit {args.limit}) — Cohesion {coh['cohesion_score']:.1f}/100 ({coh['living_pairs']} pairs)")
    print(f"  avg_trust={coh['avg_trust']:.1f} · high_trust={coh['high_trust_share']*100:.1f}% · grudges={coh['grudge_share']*100:.1f}%")
    if b["top_coalitions"]:
        print(f"  Top coalitions: {len(b['top_coalitions'])} (lead target: {b['top_coalitions'][0]['target_name']})")
    if b["top_polarizing"]:
        print(f"  Most polarizing: {b['top_polarizing'][0]['name']} (spread {b['top_polarizing'][0]['spread']:.1f})")
    if b["dormant_ties"]:
        print(f"  Dormant ties: {len(b['dormant_ties'])} (oldest idle: {b['dormant_ties'][0]['days_idle']}d)")
    return 0


def cmd_relation_hotspots(args) -> int:
    from . import trust_hotspots
    conn = dbmod.connect(args.db)
    rows = trust_hotspots.feud_hotspots(conn, limit=args.limit, min_grudge=args.min_grudge)
    if not rows:
        print("No active feud hotspots above threshold.")
        return 0
    print(f"Feud Hotspots (limit {args.limit}, min_grudge {args.min_grudge}):")
    for r in rows:
        tag = " [MUTUAL]" if r["mutual_feud"] else ""
        print(
            f"  - {r['a_name']} -> {r['b_name']}: heat={r['heat_score']:.1f} "
            f"(grudge={r['grudge']:.1f}, rev={r['reverse_grudge']:.1f}){tag}"
        )
    return 0


def cmd_relation_bonds(args) -> int:
    from . import trust_bonds
    conn = dbmod.connect(args.db)
    rows = trust_bonds.mutual_bonds(
        conn, limit=args.limit, min_trust=args.min_trust, max_grudge=args.max_grudge
    )
    if not rows:
        print("No mutual high-trust bonds matching filter.")
        return 0
    print(f"Mutual Bonds (limit {args.limit}, min_trust {args.min_trust}, max_grudge {args.max_grudge}):")
    for r in rows:
        print(
            f"  - {r['a_name']} <-> {r['b_name']}: strength={r['bond_strength']:.1f} "
            f"(trust={r['a_trust_b']:.1f}/{r['b_trust_a']:.1f}, rel={r['avg_reliability']:.1f})"
        )
    return 0


def cmd_relation_fragile(args) -> int:
    from . import trust_fragile
    conn = dbmod.connect(args.db)
    rows = trust_fragile.fragile_ties(
        conn, limit=args.limit, min_trust=args.min_trust, max_reliability=args.max_reliability
    )
    if not rows:
        print("No fragile trust ties matching filter.")
        return 0
    print(f"Fragile Ties (limit {args.limit}, min_trust {args.min_trust}, max_rel {args.max_reliability}):")
    for r in rows:
        print(
            f"  - {r['a_name']} -> {r['b_name']}: gap={r['fragility_gap']:.1f} "
            f"(trust={r['trust']:.1f}, rel={r['reliability']:.1f}, {r['reason']})"
        )
    return 0


def cmd_relation_isolated(args) -> int:
    from . import trust_isolated
    conn = dbmod.connect(args.db)
    rows = trust_isolated.isolated_residents(conn, limit=args.limit, min_trust=args.min_trust)
    if not rows:
        print("No living residents found.")
        return 0
    print(f"Isolated Residents (limit {args.limit}, min_trust {args.min_trust}):")
    for r in rows:
        print(
            f"  - {r['name']:<22} allies={r['ally_count']:>2} rivals={r['rival_count']:>2} "
            f"raters={r['rater_count']:>2} avg_in={r['avg_incoming_trust']:>5.1f}"
        )
    return 0


def cmd_gazette_brief(args) -> int:
    from . import gazette_brief
    conn = dbmod.connect(args.db)
    brief = gazette_brief.build_civic_brief(conn, limit=args.limit)
    print("Miniville Gazette — Civic & Regional Brief:")
    for line in brief["headlines"]:
        print(f"  * {line}")
    if not brief["headlines"]:
        print("  (no civic or regional bulletins yet)")
    return 0


def cmd_civic_reputation(args) -> int:
    from . import civic_reputation
    conn = dbmod.connect(args.db)
    mood = civic_reputation.market_mood_context(conn)
    cards = civic_reputation.candidate_civic_cards(conn, limit=args.limit)
    print(
        f"Civic Reputation (supply={mood['supply_index']:.2f} "
        f"freight={mood['freight_status']} strained={mood['strained']}):"
    )
    for r in cards:
        print(
            f"  - {r['name']:<22} bonus={r['civic_bonus']:.2f} standing={r['standing']:>2} "
            f"loans={r['loans_backed']} bonds={r['peace_bonds']} truces={r['truces_brokered']} "
            f"rescues={r['brigade_rescues']}"
        )
    return 0


def cmd_civic_resilience(args) -> int:
    from . import civic_resilience
    conn = dbmod.connect(args.db)
    status = civic_resilience.resilience_status(conn, limit=args.limit)
    print(
        f"Civic Resilience: upgrades={status['upgrade_count']}/{status['total_track_steps']} "
        f"recent_emergencies={len(status['recent_emergencies'])}"
    )
    for u in status["active_upgrades"]:
        print(f"  [UPGRADE Day {u['completed_day']:>3}] {u['label']} (${u['cost_cents'] / 100:.2f}) — {u['effect_summary']}")
    for e in status["recent_emergencies"]:
        buf = " [buffered]" if e["battery_buffered"] else ""
        print(f"  [EMERG   Day {e['day']:>3}] {e['trigger_kind']} ({e['district']}){buf} — {e['summary']}")
    return 0


def cmd_crisis_pulse(args) -> int:
    import sqlite3
    from . import crime, clique_rivalry
    conn = dbmod.connect(args.db)
    grid_status = "normal"
    try:
        urow = conn.execute(
            "SELECT grid_status FROM utility_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if urow and urow["grid_status"]:
            grid_status = str(urow["grid_status"])
    except sqlite3.OperationalError:
        pass
    weather_severity = 0
    try:
        wrow = conn.execute(
            "SELECT severity FROM weather_days ORDER BY day DESC LIMIT 1"
        ).fetchone()
        if wrow and wrow["severity"] is not None:
            weather_severity = int(wrow["severity"])
    except sqlite3.OperationalError:
        pass
    hardship_7d = 0
    try:
        latest = conn.execute("SELECT MAX(day) AS d FROM hardship_events").fetchone()
        if latest and latest["d"] is not None:
            hrow = conn.execute(
                "SELECT COUNT(*) AS n FROM hardship_events WHERE day > ?",
                (int(latest["d"]) - 7,),
            ).fetchone()
            hardship_7d = int(hrow["n"] or 0) if hrow else 0
    except sqlite3.OperationalError:
        pass
    escalated = 0
    try:
        riv = clique_rivalry.clique_rivalry_summary(conn, limit=10)
        if isinstance(riv, list):
            escalated = sum(1 for r in riv if r.get("escalated"))
        elif isinstance(riv, dict):
            escalated = sum(1 for r in riv.get("rivalries", []) if r.get("escalated"))
    except Exception:
        pass
    print(
        f"Crisis Pulse: grid={grid_status} weather_severity={weather_severity} "
        f"hardships_7d={hardship_7d} escalated_rivalries={escalated} "
        f"crime_offend_prob={crime.effective_offend_prob(conn):.4f} "
        f"crime_catch_chance={crime.catch_chance(conn):.4f}"
    )
    return 0


def cmd_hardship_status(args) -> int:
    from . import hardship_events
    conn = dbmod.connect(args.db)
    status = hardship_events.hardship_status(conn, limit=args.limit)
    print(
        f"Hardship Events: total={status['total']} "
        f"price_squeezes={status['price_squeezes']} "
        f"feud_flareups={status['feud_flareups']} "
        f"pantry_splits={status['pantry_splits']} "
        f"shared=${status['total_shared_cents'] / 100:.2f}"
    )
    for r in status["recent"]:
        amt = f" (${r['amount_cents'] / 100:.2f})" if r["amount_cents"] else ""
        print(f"  - Day {r['day']:>3} [{r['kind']:<13}]{amt} {r['summary']}")
    return 0


def cmd_outside_world(args) -> int:
    from . import outside_world
    conn = dbmod.connect(args.db)
    rows = outside_world.recent_history(conn, limit=args.limit)
    if not rows:
        print("No outside-world history recorded yet.")
        return 0
    print(f"Outside World Pulse (last {len(rows)} days):")
    for r in rows:
        print(
            f"  - Day {r['day']:>3} [{r['freight_status']:<7}] "
            f"supply={r['supply_index']:.2f} price=x{r['price_multiplier']:.2f} "
            f"visitors={r['visitors']:>2} mig={r['migration_pressure']:+.2f}  {r['summary']}"
        )
    return 0


def cmd_civic_guarantees(args) -> int:
    from . import civic_guarantees
    conn = dbmod.connect(args.db)
    summary = civic_guarantees.guarantees_summary(conn)
    rows = civic_guarantees.recent_guarantees(conn, limit=args.limit, kind=args.kind)
    print(
        f"Civic Guarantees: total={summary['total_events']} "
        f"loans_rescued={summary['loans_rescued']} "
        f"peace_bonds={summary['peace_bonds_posted']} "
        f"strain_alerts={summary['strain_alerts']} "
        f"backed=${summary['total_backed_cents'] / 100:.2f}"
    )
    for r in rows:
        amt = f"${r['amount_cents'] / 100:.2f}" if r["amount_cents"] else "-"
        print(f"  - Day {r['day']:>3} [{r['kind']:<14}] {amt:>8}  {r['summary']}")
    return 0


def cmd_loans(args) -> int:
    from . import banking
    conn = dbmod.connect(args.db)
    rows = banking.list_loans(conn, status=args.status, limit=args.limit)
    if not rows:
        print("no Credit Union loans matching filter")
        return 0
    print(f"{'borrower':<22} {'lender':<22} {'purpose':<22} {'rem':>8} {'status':<10}")
    for r in rows:
        purp = r["place_name"] or "household"
        print(f"  {r['borrower_name'][:20]:<20} {r['lender_name'][:20]:<20} "
              f"{purp[:20]:<20} ${r['remaining_cents']/100:>6,.0f} {r['status']:<10}")
    return 0


def cmd_tree(args) -> int:
    from . import genealogy
    conn = dbmod.connect(args.db)
    genealogy.backfill_lineage(conn)
    a = conn.execute(
        "SELECT id FROM agents WHERE name LIKE ? OR id=?",
        (f"%{args.who}%", args.who if str(args.who).isdigit() else -1),
    ).fetchone()
    if not a:
        print("no such agent")
        return 1
    tr = genealogy.family_tree(conn, int(a["id"]))
    assert tr is not None
    print(f"{tr['name']} · Gen {tr['generation']} ({tr['surname']})")
    if tr["household_tradition"]:
        print(f"  tradition: {tr['household_tradition']}")
    if tr["parents"]:
        print("  parents:   " + ", ".join(p["name"] for p in tr["parents"]))
    if tr["spouse"]:
        print(f"  {tr['spouse']['label']}:    {tr['spouse']['name']}")
    if tr["siblings"]:
        print("  siblings:  " + ", ".join(s["name"] for s in tr["siblings"]))
    if tr["children"]:
        print("  children:  " + ", ".join(f"{c['name']} ({c['age']})" for c in tr["children"]))
    return 0


def cmd_dynasties(args) -> int:
    from . import genealogy
    conn = dbmod.connect(args.db)
    genealogy.backfill_lineage(conn)
    rows = genealogy.top_dynasties(conn, limit=args.limit)
    print(f"{'surname':<20} {'living':>6} {'dec':>5} {'gen':>4} {'wealth':>12}  notables")
    for d in rows:
        notes = ", ".join(n["name"] for n in d["notables"])
        print(f"  {d['surname'][:18]:<18} {d['living']:>6} {d['deceased']:>5} "
              f"{d['generations']:>4} ${d['total_wealth_cents']/100:>10,.0f}  {notes}")
    return 0


def cmd_arcs(args) -> int:
    from . import arcs
    conn = dbmod.connect(args.db)
    rows = arcs.list_arcs(conn, status=args.status, limit=args.limit)
    if not rows:
        print("no story arcs matching filter")
        return 0
    for ar in rows:
        print(f"[{ar['status']}:{ar['kind']}] {ar['title']} (days {ar['started_day']+1}-{ar['last_day']+1}, heat={ar['heat']})")
        for ch in ar["chapters"][-3:]:
            print(f"  d{ch['day']}: {ch['text']}")
    return 0


def cmd_benchmark(args) -> int:
    """Clone the live DB to a temp file and time N days of ticks."""
    import shutil
    import tempfile
    import time
    from . import engine
    src = Path(args.db) if args.db else dbmod.DEFAULT_DB
    tmp = Path(tempfile.mkdtemp()) / "bench.db"
    dbmod.snapshot_to(src, tmp)           # WAL-safe: copy2 can tear a live db
    conn = dbmod.connect(tmp)
    seed = dbmod.get_meta(conn, "seed", "miniville")
    times = []
    total = args.days * 48
    for _ in range(total):
        t0 = time.perf_counter()
        engine.step(conn, seed)
        times.append((time.perf_counter() - t0) * 1000)
    times.sort()
    n = len(times)
    print(f"benchmark: {total} ticks on {src.name}")
    print(f"  mean={sum(times)/n:.1f}ms  p50={times[n//2]:.1f}ms  "
          f"p99={times[int(n*0.99)]:.1f}ms  max={times[-1]:.1f}ms")
    shutil.rmtree(tmp.parent, ignore_errors=True)
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="miniville")
    p.add_argument("--db", default=None, help="sqlite path (env MINIVILLE_DB)")
    sub = p.add_subparsers(dest="cmd", required=True)

    pi = sub.add_parser("init")
    pi.add_argument("--dataset", default=r"E:\Nemotron-Personas-USA")
    pi.add_argument("--agents", type=int, default=500)
    pi.add_argument("--seed", default="miniville")
    pi.set_defaults(fn=cmd_init)

    pr = sub.add_parser("run")
    pr.add_argument("--ticks", type=int, default=48)
    pr.set_defaults(fn=cmd_run)

    ps = sub.add_parser("status"); ps.set_defaults(fn=cmd_status)
    pj = sub.add_parser("inspect"); pj.add_argument("who"); pj.set_defaults(fn=cmd_inspect)
    pft = sub.add_parser("fate", help="trigger a personal event on an individual resident")
    pft.add_argument("who", help="resident name (substring) or id")
    pft.add_argument("kind", choices=["breakthrough", "mishap", "triumph", "repair", "care", "epiphany"])
    pft.set_defaults(fn=cmd_fate)
    ptr = sub.add_parser("traits", help="summary of town chronotypes, archetypes, and personal events")
    ptr.set_defaults(fn=cmd_traits)
    pam = sub.add_parser("ambitions", help="list residents' active or completed personal ambitions")
    pam.add_argument("--status", choices=["active", "completed", "all"], default="active")
    pam.add_argument("--limit", type=int, default=30)
    pam.set_defaults(fn=cmd_ambitions)
    pmt = sub.add_parser("mentorships", help="list intergenerational mentorships and household traditions")
    pmt.add_argument("--status", choices=["active", "graduated", "all"], default="all")
    pmt.add_argument("--limit", type=int, default=30)
    pmt.set_defaults(fn=cmd_mentorships)
    pks = sub.add_parser("keepsakes", help="list craftsman creations, keepsakes, and family heirlooms")
    pks.add_argument("--heirlooms", action="store_true", help="only show multi-generational heirlooms")
    pks.add_argument("--limit", type=int, default=30)
    pks.set_defaults(fn=cmd_keepsakes)
    pnb = sub.add_parser("neighborhoods", help="list district cohesion, watch vigilance, and neighborhood events")
    pnb.set_defaults(fn=cmd_neighborhoods)
    pml = sub.add_parser("milestones", help="list personal life milestones, anniversaries, and retirement send-offs")
    pml.add_argument("--limit", type=int, default=30)
    pml.set_defaults(fn=cmd_milestones)
    pcu = sub.add_parser("culture", help="list works exhibited in the Town Cultural Commons (library, gallery, stage)")
    pcu.add_argument("--limit", type=int, default=30)
    pcu.set_defaults(fn=cmd_culture)
    pdr = sub.add_parser("diary", help="read residents' personal diaries and hometown correspondence")
    pdr.add_argument("who", nargs="?", default=None, help="optional resident name or id")
    pdr.add_argument("--limit", type=int, default=25)
    pdr.set_defaults(fn=cmd_diary)
    pcp = sub.add_parser("competitions", help="list seasonal town competitions and Blue-Ribbon champions")
    pcp.add_argument("--limit", type=int, default=25)
    pcp.set_defaults(fn=cmd_competitions)
    ppj = sub.add_parser("projects", help="list civic improvement projects, funding, and volunteer hours")
    ppj.set_defaults(fn=cmd_projects)
    phl = sub.add_parser("health", help="town public health, athletic vitality, and hospital rounds summary")
    phl.set_defaults(fn=cmd_health)
    ppets = sub.add_parser("pets", help="show household pet companions and park encounters")
    ppets.add_argument("--limit", type=int, default=20)
    ppets.set_defaults(fn=cmd_pets)

    pmkt = sub.add_parser("market", help="show weekend flea-market and yard-sale trades")
    pmkt.add_argument("--limit", type=int, default=20)
    pmkt.set_defaults(fn=cmd_market)

    pyth = sub.add_parser("youth", help="show school youth discoveries and civic scholarships")
    pyth.add_argument("--limit", type=int, default=20)
    pyth.set_defaults(fn=cmd_youth)

    phist = sub.add_parser("history", help="show town historical eras and Hall of Fame")
    phist.set_defaults(fn=cmd_history)

    prad = sub.add_parser("radio", help="show WMNV 94.3 FM radio broadcasts and oral histories")
    prad.add_argument("--limit", type=int, default=20)
    prad.set_defaults(fn=cmd_radio)

    pgld = sub.add_parser("guilds", help="show chartered craft guilds and masterpiece grants")
    pgld.set_defaults(fn=cmd_guilds)

    phar = sub.add_parser("harvest", help="show seasonal harvest co-op sales and shared baskets")
    phar.add_argument("--limit", type=int, default=20)
    phar.set_defaults(fn=cmd_harvest)

    pspt = sub.add_parser("sports", help="show inter-district sports standings and Saturday derbies")
    pspt.add_argument("--limit", type=int, default=15)
    pspt.set_defaults(fn=cmd_sports)

    pbrg = sub.add_parser("brigade", help="show Volunteer Fire Brigade roster, drills, and rebuilds")
    pbrg.add_argument("--limit", type=int, default=20)
    pbrg.set_defaults(fn=cmd_brigade)

    pbkc = sub.add_parser("bookclub", help="show Town Book Club selections and author signings")
    pbkc.add_argument("--limit", type=int, default=20)
    pbkc.set_defaults(fn=cmd_bookclub)

    pren = sub.add_parser("renovations", help="show household porch additions, studios, and garden upgrades")
    pren.add_argument("--limit", type=int, default=20)
    pren.set_defaults(fn=cmd_renovations)

    pjub = sub.add_parser("jubilee", help="show Founders' Jubilee honourees and sealed Time Capsules")
    pjub.set_defaults(fn=cmd_jubilee)

    ptht = sub.add_parser("theater", help="show Town Theater Troupe playbills and box-office premieres")
    ptht.add_argument("--limit", type=int, default=20)
    ptht.set_defaults(fn=cmd_theater)

    ptlb = sub.add_parser("toollibrary", help="show Tool Library, Seed Bank swaps, and Community Orchard gleaning")
    ptlb.add_argument("--limit", type=int, default=20)
    ptlb.set_defaults(fn=cmd_toollibrary)

    pplq = sub.add_parser("plaques", help="show dedicated Municipal Historical Plaques and walking tours")
    pplq.add_argument("--limit", type=int, default=20)
    pplq.set_defaults(fn=cmd_plaques)

    psab = sub.add_parser("sabbaticals", help="show Resident Memoirs and Town Lyceum Masterclasses")
    psab.add_argument("--limit", type=int, default=20)
    psab.set_defaults(fn=cmd_sabbaticals)

    psy = sub.add_parser("sync", help="print agent claims and operator priority queue from AGENT_SYNC.md")
    psy.set_defaults(fn=cmd_sync)
    pmn = sub.add_parser("monologue", help="single-resident inner monologue (bounded 1-call LLM or raw)")
    pmn.add_argument("who", help="resident name (substring) or id")
    pmn.add_argument("--provider", choices=["vw", "hf", "ollama", "raw"], default="vw")
    pmn.set_defaults(fn=cmd_monologue)
    pc = sub.add_parser("chronicle"); pc.add_argument("day", type=int); pc.set_defaults(fn=cmd_chronicle)
    pd = sub.add_parser("digest")
    pd.add_argument("--day", type=int, required=True)
    pd.add_argument("--max", type=int, default=20)
    pd.set_defaults(fn=cmd_digest)
    pw = sub.add_parser("narrate-write")
    pw.add_argument("--day", type=int, required=True)
    pw.add_argument("--file", default=None, help="read prose from file instead of stdin")
    pw.add_argument("--source", default="agent")
    pw.set_defaults(fn=cmd_narrate_write)
    pn = sub.add_parser("narrate")
    pn.add_argument("--day", type=int, required=True)
    pn.add_argument("--provider", choices=["vw", "hf", "ollama", "raw"], default="vw",
                    help="vw = vault-inference gateway (preferred), "
                         "hf = Hugging Face Inference direct (budget-capped $1.50), "
                         "ollama = local, raw = no LLM")
    pn.add_argument("--hf-model", default="openai/gpt-oss-20b:deepinfra",
                    help="HF provider model, e.g. openai/gpt-oss-20b:deepinfra")
    pn.add_argument("--ollama-model", default="gemma4:e2b-it-qat")
    pn.add_argument("--vw-model", default="",
                    help="vault-inference model id (empty = gateway default)")
    pn.add_argument("--max", type=int, default=5)
    pn.set_defaults(fn=cmd_narrate)
    pb = sub.add_parser("backup"); pb.set_defaults(fn=cmd_backup)
    pdy = sub.add_parser("daily", help="advance days + narrate + snapshot")
    pdy.add_argument("--days", type=int, default=1)
    pdy.add_argument("--provider", choices=["vw", "hf", "ollama", "raw"], default="vw")
    pdy.add_argument("--max", type=int, default=5,
                     help="max narration calls per day")
    pdy.add_argument("--write", action="store_true",
                     help="store narrated blurbs into narratives table")
    pdy.add_argument("--skip-narrate", action="store_true")
    pdy.set_defaults(fn=cmd_daily)
    pv = sub.add_parser("serve", help="read-only observer UI")
    pv.add_argument("--host", default="127.0.0.1")
    pv.add_argument("--port", type=int, default=8787)
    pv.add_argument("--live-step", type=float, default=0.0, help="Advance 1 tick every N seconds in background for TV mode")
    pv.set_defaults(fn=cmd_serve)
    pm = sub.add_parser("benchmark", help="time ticks on a temp copy of the DB")
    pm.add_argument("--days", type=int, default=1)
    pm.set_defaults(fn=cmd_benchmark)
    pg = sub.add_parser("immigrate", help="move unused dataset personas into town")
    pg.add_argument("--n", type=int, default=25)
    pg.add_argument("--dataset", default=r"E:\Nemotron-Personas-USA")
    pg.set_defaults(fn=cmd_immigrate)
    pnp = sub.add_parser("newspaper", help="print or publish a weekly Gazette edition")
    pnp.add_argument("--week", type=int, default=None,
                     help="1-based week to (re)publish; omit for the latest")
    pnp.set_defaults(fn=cmd_newspaper)
    prf = sub.add_parser("reflect", help="distill residents' memories into reflections")
    prf.add_argument("--limit", type=int, default=0)
    prf.set_defaults(fn=cmd_reflect)
    pec = sub.add_parser("economy", help="money supply, businesses, wages")
    pec.add_argument("--days", type=int, default=10,
                     help="also print the last N daily economy rows")
    pec.set_defaults(fn=cmd_economy)
    psk = sub.add_parser("shock", help="god mode: inject a closure | fire | festival")
    psk.add_argument("kind", choices=["closure", "fire", "festival"])
    psk.add_argument("venue", help="venue name (substring match) or place id")
    psk.add_argument("--day", type=int, default=None,
                     help="1-based day the shock lands (default: today for "
                          "closure/fire, tomorrow for festival)")
    psk.add_argument("--days", type=int, default=None,
                     help="days until the venue reopens (fire default 14; "
                          "closure default follows the market's 21-day rule)")
    psk.set_defaults(fn=cmd_shock)
    plk = sub.add_parser("shocks", help="list injected shocks")
    plk.set_defaults(fn=cmd_shocks)
    pjb = sub.add_parser("rebalance-jobs",
                         help="move surplus jobs onto the venues that need them")
    pjb.set_defaults(fn=cmd_rebalance_jobs)
    pgf = sub.add_parser("form-groups",
                         help="found the town's congregations and clubs")
    pgf.set_defaults(fn=cmd_form_groups)
    pgl = sub.add_parser("groups", help="list the town's affiliations")
    pgl.set_defaults(fn=cmd_groups)
    pco = sub.add_parser("council", help="seats, policies and the next election")
    pco.set_defaults(fn=cmd_council)
    pel = sub.add_parser("election", help="hold a town election now")
    pel.set_defaults(fn=cmd_election)
    pmo = sub.add_parser("motion", help="put a motion to the council now")
    pmo.set_defaults(fn=cmd_motion)
    pyr = sub.add_parser("year-in-review",
                         help="a year of the town, read back from its ledger")
    pyr.add_argument("--year", type=int, default=None,
                     help="calendar year (default: the one just ended)")
    pyr.set_defaults(fn=cmd_year_in_review)
    pin = sub.add_parser("influence", help="who actually runs this town")
    pin.add_argument("--top", type=int, default=12)
    pin.set_defaults(fn=cmd_influence)
    ptv = sub.add_parser("tv", help="Inspect the 10-foot TV Director snapshot")
    ptv.add_argument("--movers", type=int, default=10)
    ptv.set_defaults(fn=cmd_tv)
    pwth = sub.add_parser("weather", help="Show today's weather and 14-day climate log")
    pwth.add_argument("--limit", type=int, default=14)
    pwth.set_defaults(fn=cmd_weather)
    pfest = sub.add_parser("festivals", help="List seasonal town festivals and winners")
    pfest.add_argument("--limit", type=int, default=12)
    pfest.set_defaults(fn=cmd_festivals)
    pmus = sub.add_parser("museum", help="Show Miniville Museum exhibits and visitor stats")
    pmus.add_argument("--limit", type=int, default=24)
    pmus.set_defaults(fn=cmd_museum)
    pcpi = sub.add_parser("cpi", help="Show town CPI and sector price multipliers")
    pcpi.add_argument("--days", type=int, default=14)
    pcpi.set_defaults(fn=cmd_cpi)
    ptrn = sub.add_parser("transit", help="Show Town Transit & Bus Loop ridership and punctuality")
    ptrn.add_argument("--days", type=int, default=14)
    ptrn.set_defaults(fn=cmd_transit)
    pawd = sub.add_parser("awards", help="Show Town Awards & Civic Honors recipients")
    pawd.add_argument("--limit", type=int, default=20)
    pawd.set_defaults(fn=cmd_awards)
    ppot = sub.add_parser("potlucks", help="Show Community Potlucks & Block Parties")
    ppot.add_argument("--limit", type=int, default=16)
    ppot.set_defaults(fn=cmd_potlucks)
    pexp = sub.add_parser("expansion", help="Show Dynamic Town Expansions & new landmarks")
    pexp.add_argument("--limit", type=int, default=20)
    pexp.set_defaults(fn=cmd_expansion)
    preg = sub.add_parser("regional", help="Show Sister Towns tourism & regional trade")
    preg.add_argument("--days", type=int, default=14)
    preg.set_defaults(fn=cmd_regional)
    pded = sub.add_parser("deeds", help="Show Real Estate home deeds and mortgages")
    pded.add_argument("--limit", type=int, default=25)
    pded.set_defaults(fn=cmd_deeds)
    pcrt = sub.add_parser("courts", help="Show Town Courts hearings, mediation, and verdicts")
    pcrt.add_argument("--limit", type=int, default=20)
    pcrt.set_defaults(fn=cmd_courts)
    pchp = sub.add_parser("chapters", help="Show multi-step Resident Life Chapters")
    pchp.add_argument("--status", choices=["all", "active", "completed", "closed"], default="all")
    pchp.add_argument("--limit", type=int, default=24)
    pchp.set_defaults(fn=cmd_chapters)
    putl = sub.add_parser("utilities", help="Show Town Utilities & Renewable Power Grid")
    putl.add_argument("--days", type=int, default=14)
    putl.set_defaults(fn=cmd_utilities)
    pobs = sub.add_parser("observatory", help="Show Greenhill Skywatch & Town Almanac events")
    pobs.add_argument("--limit", type=int, default=20)
    pobs.set_defaults(fn=cmd_observatory)
    pcui = sub.add_parser("cuisine", help="Show Town Culinary Heritage & signature recipes")
    pcui.add_argument("--limit", type=int, default=24)
    pcui.set_defaults(fn=cmd_cuisine)
    pmus2 = sub.add_parser("music", help="Show Town Ensembles & live music performances")
    pmus2.add_argument("--limit", type=int, default=20)
    pmus2.set_defaults(fn=cmd_music)
    prel = sub.add_parser("relief", help="Show Community Chest & Mutual Weather Relief drives")
    prel.add_argument("--limit", type=int, default=20)
    prel.set_defaults(fn=cmd_relief)
    ptab = sub.add_parser("tabletop", help="Show Town Chess & Tabletop League standings and matches")
    ptab.add_argument("--limit", type=int, default=20)
    ptab.set_defaults(fn=cmd_tabletop)
    pmar = sub.add_parser("marina", help="Show Lakeshore Anglers' Club & Sailboat Regattas")
    pmar.add_argument("--limit", type=int, default=20)
    pmar.set_defaults(fn=cmd_marina)
    pbot = sub.add_parser("botany", help="Show Botanical Conservatory & Town Apiary events")
    pbot.add_argument("--limit", type=int, default=20)
    pbot.set_defaults(fn=cmd_botany)
    ppst = sub.add_parser("postcards", help="Show Town Darkroom & Postcard Press series")
    ppst.add_argument("--limit", type=int, default=20)
    ppst.set_defaults(fn=cmd_postcards)
    pcer = sub.add_parser("ceramics", help="Show Pottery Kiln & Town Ceramics Studio firings")
    pcer.add_argument("--limit", type=int, default=20)
    pcer.set_defaults(fn=cmd_ceramics)
    pbrd = sub.add_parser("birding", help="Show Audubon Birding Circle & Migration Almanac walks")
    pbrd.add_argument("--limit", type=int, default=20)
    pbrd.set_defaults(fn=cmd_birding)
    pqlt = sub.add_parser("quilt", help="Show Community Quilt Bee & Heirloom Patchwork Guild events")
    pqlt.add_argument("--limit", type=int, default=20)
    pqlt.set_defaults(fn=cmd_quilt)
    pcin = sub.add_parser("cinema", help="Show Classic Film Society & Outdoor Movie Nights")
    pcin.add_argument("--limit", type=int, default=20)
    pcin.set_defaults(fn=cmd_cinema)
    pfer = sub.add_parser("fermentation", help="Show Cider Press & Fermentation Cellar batches")
    pfer.add_argument("--limit", type=int, default=20)
    pfer.set_defaults(fn=cmd_fermentation)
    plan = sub.add_parser("lanterns", help="Show River Lantern Vigils & Seasonal Solstice Walks")
    plan.add_argument("--limit", type=int, default=20)
    plan.set_defaults(fn=cmd_lanterns)
    pcom = sub.add_parser("community-life", help="Show unified digest of v0.71-v0.82 village clubs")
    pcom.set_defaults(fn=cmd_community_life)
    pbak = sub.add_parser("baking", help="Show Sourdough Bakery Co-op bread exchanges")
    pbak.add_argument("--limit", type=int, default=20)
    pbak.set_defaults(fn=cmd_baking)

    pban = sub.add_parser("bandstand", help="Show Brass Bandstand & gazebo concerts")
    pban.add_argument("--limit", type=int, default=15)
    pban.set_defaults(fn=cmd_bandstand)

    prep = sub.add_parser("repair-cafe", help="Show Fix-It Repair Cafe & tool-mending nights")
    prep.add_argument("--limit", type=int, default=15)
    prep.set_defaults(fn=cmd_repair_cafe)

    pbkb = sub.add_parser("bookbindery", help="Show Hand-Bound Bookbindery & Zine Press editions")
    pbkb.add_argument("--limit", type=int, default=15)
    pbkb.set_defaults(fn=cmd_bookbindery)

    prink = sub.add_parser("ice-rink", help="Show Seasonal Pond Skate & Roller Social nights")
    prink.add_argument("--limit", type=int, default=15)
    prink.set_defaults(fn=cmd_ice_rink)

    pseed = sub.add_parser("seed-library", help="Show Heirloom Seed Library & Garden Swaps")
    pseed.add_argument("--limit", type=int, default=15)
    pseed.set_defaults(fn=cmd_seed_library)

    pkite = sub.add_parser("kite-club", help="Show Meadow Kite Flyers & Wind Festival meets")
    pkite.add_argument("--limit", type=int, default=15)
    pkite.set_defaults(fn=cmd_kite_club)

    pvin = sub.add_parser("vinyl-swap", help="Show Vinyl Record Swap & Listening Lounge nights")
    pvin.add_argument("--limit", type=int, default=15)
    pvin.set_defaults(fn=cmd_vinyl_swap)

    psg = sub.add_parser("stargazing", help="Show Rooftop Stargazing & Comet Watch nights")
    psg.add_argument("--limit", type=int, default=15)
    psg.set_defaults(fn=cmd_stargazing)

    ptriv = sub.add_parser("trivia-night", help="Show Town Trivia Night & Pub Quiz results")
    ptriv.add_argument("--limit", type=int, default=15)
    ptriv.set_defaults(fn=cmd_trivia_night)

    pcal = sub.add_parser("community-calendar", help="Show unified timeline across all 20 village clubs")
    pcal.add_argument("--limit", type=int, default=25)
    pcal.add_argument("--club", type=str, default=None)
    pcal.set_defaults(fn=cmd_community_calendar)

    prel = sub.add_parser("relations", help="Show bounded social graph, trust ledger & coalitions summary")
    prel.add_argument("--limit", type=int, default=8)
    prel.set_defaults(fn=cmd_relations)

    pgos = sub.add_parser("gossip", help="Show bounded clique gossip & reputation ripples")
    pgos.add_argument("--limit", type=int, default=15)
    pgos.set_defaults(fn=cmd_gossip)

    prec = sub.add_parser("reconciliation", help="Show mediator-brokered reconciliation truces")
    prec.add_argument("--limit", type=int, default=15)
    prec.set_defaults(fn=cmd_reconciliation)

    pall = sub.add_parser("alliances", help="Show cross-household alliances")
    pall.add_argument("--limit", type=int, default=12)
    pall.set_defaults(fn=cmd_alliances)

    pma = sub.add_parser("mutual-aid", help="Show conserved mutual aid transfers")
    pma.add_argument("--limit", type=int, default=15)
    pma.set_defaults(fn=cmd_mutual_aid)

    pst = sub.add_parser("storylines", help="Show emergent relational storylines digest")
    pst.set_defaults(fn=cmd_storylines)

    pcr = sub.add_parser("clique-rivalries", help="Show inter-clique tension & rivalry index")
    pcr.add_argument("--limit", type=int, default=10)
    pcr.set_defaults(fn=cmd_clique_rivalries)

    pdos = sub.add_parser("relation-dossier", help="Show bounded relational dossier for a resident")
    pdos.add_argument("agent_id", type=int)
    pdos.add_argument("--limit", type=int, default=5)
    pdos.set_defaults(fn=cmd_relation_dossier)

    prh = sub.add_parser("relation-health", help="Show village social cohesion, polarization & DB row counts")
    prh.add_argument("--limit", type=int, default=30)
    prh.set_defaults(fn=cmd_relation_health)

    prex = sub.add_parser("relation-export", help="Export compact bounded relational JSON snapshot")
    prex.add_argument("--out", default="", help="Optional output file path")
    prex.add_argument("--limit", type=int, default=20)
    prex.set_defaults(fn=cmd_relation_export)

    psp = sub.add_parser("social-pillars", help="Show top village pillars by trust-weighted social capital")
    psp.add_argument("--limit", type=int, default=10)
    psp.set_defaults(fn=cmd_social_pillars)

    pcg = sub.add_parser("clique-gatherings", help="Show recent emergent clique gatherings")
    pcg.add_argument("--limit", type=int, default=10)
    pcg.set_defaults(fn=cmd_clique_gatherings)

    phg = sub.add_parser("household-gifts", help="Show conserved cross-household alliance gifts")
    phg.add_argument("--limit", type=int, default=15)
    phg.set_defaults(fn=cmd_household_gifts)

    pri = sub.add_parser("relation-indexes", help="Ensure composite SQLite relational indexes exist")
    pri.set_defaults(fn=cmd_relation_indexes)

    phs = sub.add_parser("household-solidarity", help="Show internal household solidarity rankings")
    phs.add_argument("--limit", type=int, default=15)
    phs.set_defaults(fn=cmd_household_solidarity)

    prd = sub.add_parser("relation-digest", help="Print unified relational health & storylines digest")
    prd.set_defaults(fn=cmd_relation_digest)

    pta = sub.add_parser("trust-asymmetries", help="Show sharpest one-sided trust imbalances")
    pta.add_argument("--limit", type=int, default=10)
    pta.set_defaults(fn=cmd_trust_asymmetries)

    pra = sub.add_parser("relation-audit", help="Run fast SQLite relational integrity & wallet sanity audit")
    pra.set_defaults(fn=cmd_relation_audit)

    prb = sub.add_parser("relation-bench", help="Benchmark bounded relational SQLite query latency")
    prb.set_defaults(fn=cmd_relation_bench)

    pgp = sub.add_parser("gossip-pulse", help="Show most-talked-about residents in recent gossip")
    pgp.add_argument("--limit", type=int, default=10)
    pgp.set_defaults(fn=cmd_gossip_pulse)

    psb = sub.add_parser("social-brokers", help="Show cross-clique bridge brokers")
    psb.add_argument("--limit", type=int, default=10)
    psb.set_defaults(fn=cmd_social_brokers)

    pcm = sub.add_parser("clique-morale", help="Show per-circle cohesion and morale snapshot")
    pcm.add_argument("--limit", type=int, default=15)
    pcm.set_defaults(fn=cmd_clique_morale)

    pbm = sub.add_parser("bond-milestones", help="Show mutual high-trust bond milestones")
    pbm.add_argument("--limit", type=int, default=15)
    pbm.set_defaults(fn=cmd_bond_milestones)

    paa = sub.add_parser("active-alliances", help="Show active cross-household alliances with gift counts")
    paa.add_argument("--limit", type=int, default=10)
    paa.set_defaults(fn=cmd_active_alliances)

    pdoc = sub.add_parser("relation-doctor", help="Run unified relational diagnostics, index check & trend report")
    pdoc.set_defaults(fn=cmd_relation_doctor)

    prf = sub.add_parser("relation-feed", help="Show recent notable relational events")
    prf.add_argument("--limit", type=int, default=20)
    prf.set_defaults(fn=cmd_relation_feed)

    prs = sub.add_parser("relation-stats", help="Show row counts across all relational SQLite tables")
    prs.set_defaults(fn=cmd_relation_stats)

    prr = sub.add_parser("relation-reasons", help="Show top bounded trust_scores reasons")
    prr.add_argument("--limit", type=int, default=15)
    prr.set_defaults(fn=cmd_relation_reasons)

    prl = sub.add_parser("relation-leaderboard", help="Show most-trusted and highest-grudge residents")
    prl.add_argument("--limit", type=int, default=10)
    prl.set_defaults(fn=cmd_relation_leaderboard)

    prd_dyads = sub.add_parser("relation-dyads", help="Show strongest mutual bonds and hottest rivalries")
    prd_dyads.add_argument("--limit", type=int, default=10)
    prd_dyads.set_defaults(fn=cmd_relation_dyads)

    pr_recent = sub.add_parser("relation-recent", help="Show most recently updated trust_scores edges")
    pr_recent.add_argument("--limit", type=int, default=15)
    pr_recent.add_argument("--min-day", type=int, default=0)
    pr_recent.set_defaults(fn=cmd_relation_recent)

    prg = sub.add_parser("relation-grudges", help="Show active grudge hotspots and mutual feuds")
    prg.add_argument("--limit", type=int, default=15)
    prg.add_argument("--min-grudge", type=float, default=10.0)
    prg.set_defaults(fn=cmd_relation_grudges)

    prp = sub.add_parser("relation-pair", help="Inspect bidirectional trust between two residents")
    prp.add_argument("a_id", type=int)
    prp.add_argument("b_id", type=int)
    prp.set_defaults(fn=cmd_relation_pair)

    pr_rel = sub.add_parser("relation-reliability", help="Show most and least reliable residents")
    pr_rel.add_argument("--limit", type=int, default=10)
    pr_rel.set_defaults(fn=cmd_relation_reliability)

    pr_dist = sub.add_parser("relation-distribution", help="Show 5-bucket histogram of living trust scores")
    pr_dist.set_defaults(fn=cmd_relation_distribution)

    pr_asym = sub.add_parser("relation-asymmetry", help="Show most lopsided trust pairs")
    pr_asym.add_argument("--limit", type=int, default=15)
    pr_asym.add_argument("--min-gap", type=float, default=15.0)
    pr_asym.set_defaults(fn=cmd_relation_asymmetry)

    pr_reach = sub.add_parser("relation-reach", help="Rank residents by high-trust ally count")
    pr_reach.add_argument("--limit", type=int, default=10)
    pr_reach.add_argument("--min-trust", type=float, default=60.0)
    pr_reach.set_defaults(fn=cmd_relation_reach)

    pr_coh = sub.add_parser("relation-cohesion", help="Show town-wide social cohesion pulse")
    pr_coh.set_defaults(fn=cmd_relation_cohesion)

    pr_pol = sub.add_parser("relation-polarity", help="Show most polarizing residents by trust spread")
    pr_pol.add_argument("--limit", type=int, default=10)
    pr_pol.add_argument("--min-raters", type=int, default=2)
    pr_pol.set_defaults(fn=cmd_relation_polarity)

    pr_med = sub.add_parser("relation-mediators", help="Find mutual trusted peacemakers between two residents")
    pr_med.add_argument("a_id", type=int)
    pr_med.add_argument("b_id", type=int)
    pr_med.add_argument("--limit", type=int, default=5)
    pr_med.add_argument("--min-trust", type=float, default=60.0)
    pr_med.set_defaults(fn=cmd_relation_mediators)

    pr_coal = sub.add_parser("relation-coalitions", help="Show resident pairs sharing a common rival")
    pr_coal.add_argument("--limit", type=int, default=10)
    pr_coal.add_argument("--min-grudge", type=float, default=10.0)
    pr_coal.set_defaults(fn=cmd_relation_coalitions)

    pr_dorm = sub.add_parser("relation-dormant", help="Show long-idle trust ties ready for rekindling")
    pr_dorm.add_argument("--limit", type=int, default=15)
    pr_dorm.add_argument("--min-age-days", type=int, default=14)
    pr_dorm.add_argument("--current-day", type=int, default=None)
    pr_dorm.set_defaults(fn=cmd_relation_dormant)

    pr_brief = sub.add_parser("relation-brief", help="Show unified town relations briefing")
    pr_brief.add_argument("--limit", type=int, default=5)
    pr_brief.set_defaults(fn=cmd_relation_brief)

    pr_hot = sub.add_parser("relation-hotspots", help="Show highest-risk feud hotspots")
    pr_hot.add_argument("--limit", type=int, default=15)
    pr_hot.add_argument("--min-grudge", type=float, default=10.0)
    pr_hot.set_defaults(fn=cmd_relation_hotspots)

    pr_bonds = sub.add_parser("relation-bonds", help="Show strongest mutual trusted bonds")
    pr_bonds.add_argument("--limit", type=int, default=15)
    pr_bonds.add_argument("--min-trust", type=float, default=65.0)
    pr_bonds.add_argument("--max-grudge", type=float, default=5.0)
    pr_bonds.set_defaults(fn=cmd_relation_bonds)

    pr_frag = sub.add_parser("relation-fragile", help="Show high-trust yet unreliable ties")
    pr_frag.add_argument("--limit", type=int, default=15)
    pr_frag.add_argument("--min-trust", type=float, default=60.0)
    pr_frag.add_argument("--max-reliability", type=float, default=45.0)
    pr_frag.set_defaults(fn=cmd_relation_fragile)

    pr_iso = sub.add_parser("relation-isolated", help="Show living residents with fewest trusted allies")
    pr_iso.add_argument("--limit", type=int, default=15)
    pr_iso.add_argument("--min-trust", type=float, default=55.0)
    pr_iso.set_defaults(fn=cmd_relation_isolated)
    pcp = sub.add_parser("crisis-pulse", help="Show live grid, weather, hardship, rivalry, and crime pressure")
    pcp.set_defaults(fn=cmd_crisis_pulse)
    phs = sub.add_parser("hardship-status", help="Show compound hardship events, flare-ups, and pantry splits")
    phs.add_argument("--limit", type=int, default=15)
    phs.set_defaults(fn=cmd_hardship_status)
    pgb = sub.add_parser("gazette-brief", help="Show unified civic, resilience, and regional press brief")
    pgb.add_argument("--limit", type=int, default=5)
    pgb.set_defaults(fn=cmd_gazette_brief)
    pcrep = sub.add_parser("civic-reputation", help="Show cross-system civic reputation rankings for elections")
    pcrep.add_argument("--limit", type=int, default=12)
    pcrep.set_defaults(fn=cmd_civic_reputation)
    pcr = sub.add_parser("civic-resilience", help="Show emergency resilience responses and modernization upgrades")
    pcr.add_argument("--limit", type=int, default=15)
    pcr.set_defaults(fn=cmd_civic_resilience)
    powd = sub.add_parser("outside-world", help="Show outside-world freight, supply, tourism, and migration pulse")
    powd.add_argument("--limit", type=int, default=14)
    powd.set_defaults(fn=cmd_outside_world)
    pcg = sub.add_parser("civic-guarantees", help="Show trust-backed loan guarantees, peace bonds, and strain alerts")
    pcg.add_argument("--limit", type=int, default=20)
    pcg.add_argument("--kind", choices=["loan_cosign", "peace_bond", "fragile_strain"], default=None)
    pcg.set_defaults(fn=cmd_civic_guarantees)
    plon = sub.add_parser("loans", help="List peer-backed Credit Union loans")
    plon.add_argument("--status", choices=["active", "repaid", "defaulted", "all"], default="all")
    plon.add_argument("--limit", type=int, default=40)
    plon.set_defaults(fn=cmd_loans)
    ptree = sub.add_parser("tree", help="Print family tree for a resident")
    ptree.add_argument("who", help="resident name (substring) or id")
    ptree.set_defaults(fn=cmd_tree)
    pdyn = sub.add_parser("dynasties", help="List top generational family dynasties")
    pdyn.add_argument("--limit", type=int, default=15)
    pdyn.set_defaults(fn=cmd_dynasties)
    parc = sub.add_parser("arcs", help="List emergent multi-day story arcs")
    parc.add_argument("--status", choices=["active", "resolved", "all"], default="all")
    parc.add_argument("--limit", type=int, default=15)
    parc.set_defaults(fn=cmd_arcs)

    args = p.parse_args(argv)
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
