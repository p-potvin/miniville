"""End-to-end conservation, API, and TV snapshot tests for v0.71-v0.82 modules."""
from __future__ import annotations

from fastapi.testclient import TestClient

from miniville import (
    baking,
    bandstand,
    birding,
    bookbindery,
    botany,
    ceramics,
    cinema,
    db as dbmod,
    fermentation,
    ice_rink,
    kite_club,
    lanterns,
    marina,
    postcards,
    quilt,
    repair_cafe,
    seed_library,
    stargazing,
    tabletop,
    trivia_night,
    vinyl_swap,
    world,
)
from miniville.ui.server import create_app


def _seed_village(tmp_path):
    db_path = tmp_path / "integ.db"
    conn = dbmod.connect(db_path)
    world.create_world(conn)
    conn.execute("UPDATE town_account SET balance_cents = 1000000 WHERE id = 1")
    home = conn.execute("SELECT id FROM places LIMIT 1").fetchone()["id"]
    hobbies = (
        '["chess","fishing","gardening","photography","pottery",'
        '"birding","quilting","film","cooking","reading"]'
    )
    for i in range(1, 13):
        conn.execute(
            """INSERT INTO agents (uuid, name, sex, age, marital_status, occupation,
               hobbies_json, home_place_id, alive, is_child)
               VALUES (?, ?, 'Female', ?, 'never_married', 'artisan', ?, ?, 1, 0)""",
            (f"u{i}", f"Resident {i}", 25 + i * 4, hobbies, home),
        )
        aid = conn.execute("SELECT last_insert_rowid() AS id").fetchone()["id"]
        conn.execute(
            """INSERT INTO agent_state (agent_id, place_id, money_cents, fun, social, stress, hunger)
               VALUES (?, ?, 20000, 50, 50, 30, 30)""",
            (aid, home),
        )
    conn.execute(
        "INSERT OR REPLACE INTO weather_days (day, condition, temp_f, severity) "
        "VALUES (171, 'clear', 74.0, 0)"
    )
    dbmod.set_meta(conn, "seed", "integ-seed")
    dbmod.set_meta(conn, "tick", str(171 * 48))
    conn.commit()
    return db_path, conn


def _total_money(conn) -> int:
    wallets = conn.execute("SELECT COALESCE(SUM(money_cents), 0) AS n FROM agent_state").fetchone()["n"]
    town = conn.execute("SELECT balance_cents FROM town_account WHERE id = 1").fetchone()["balance_cents"]
    return int(wallets) + int(town)


def test_v071_v082_full_conservation_and_api(tmp_path):
    db_path, conn = _seed_village(tmp_path)
    before = _total_money(conn)

    # Fire all 10 new modules over a simulated year slice
    for day in (10, 28, 79, 120, 171, 200, 265, 355):
        tabletop.daily_tabletop(conn, day, "integ", force=True)
        marina.daily_marina(conn, day, "integ", force=True)
        botany.daily_botany(conn, day, "integ", force=True)
        postcards.daily_postcards(conn, day, "integ", force=True)
        ceramics.daily_ceramics(conn, day, "integ", force=True)
        birding.daily_birding(conn, day, "integ", force=True)
        quilt.daily_quilt(conn, day, "integ", force=True)
        cinema.daily_cinema(conn, day, "integ", force=True)
        fermentation.daily_fermentation(conn, day, "integ", force=True)
        lanterns.daily_lanterns(conn, day, "integ", force=True)
        baking.daily_baking(conn, day, "integ", force=True)
        bandstand.daily_bandstand(conn, day, "integ", force=True)
        repair_cafe.daily_repair_cafe(conn, day, "integ", force=True)
        bookbindery.daily_bookbindery(conn, day, "integ", force=True)
        ice_rink.daily_ice_rink(conn, day, "integ", force=True)
        seed_library.daily_seed_library(conn, day, "integ", force=True)
        kite_club.daily_kite_club(conn, day, "integ", force=True)
        vinyl_swap.daily_vinyl_swap(conn, day, "integ", force=True)
        stargazing.daily_stargazing(conn, day, "integ", force=True)
        trivia_night.daily_trivia_night(conn, day, "integ", force=True)
        assert _total_money(conn) == before, f"money conservation violated on day {day}"

    conn.commit()
    conn.close()

    client = TestClient(create_app(db_path))
    for path in (
        "/api/tabletop",
        "/api/marina",
        "/api/botany",
        "/api/postcards",
        "/api/ceramics",
        "/api/birding",
        "/api/quilt",
        "/api/cinema",
        "/api/fermentation",
        "/api/lanterns",
        "/api/baking",
        "/api/bandstand",
        "/api/repair-cafe",
        "/api/bookbindery",
        "/api/ice-rink",
        "/api/seed-library",
        "/api/kite-club",
        "/api/vinyl-swap",
        "/api/stargazing",
        "/api/trivia-night",
    ):
        resp = client.get(path)
        assert resp.status_code == 200, f"{path} returned {resp.status_code}"

    tv_resp = client.get("/api/tv")
    assert tv_resp.status_code == 200
    payload = tv_resp.json()
    for key in (
        "tabletop",
        "marina",
        "botany",
        "postcards",
        "ceramics",
        "birding",
        "quilt",
        "cinema",
        "fermentation",
        "lanterns",
        "baking",
        "bandstand",
        "repair_cafe",
        "bookbindery",
        "ice_rink",
        "seed_library",
        "kite_club",
        "vinyl_swap",
        "stargazing",
        "trivia_night",
    ):
        assert key in payload, f"missing TV snapshot key: {key}"

    cl_resp = client.get("/api/community-life")
    assert cl_resp.status_code == 200
    assert len(cl_resp.json()) == 20
