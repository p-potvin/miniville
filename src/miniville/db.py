"""SQLite persistence layer. One file = one world."""
from __future__ import annotations

import os
import sqlite3
from pathlib import Path

DEFAULT_DB = Path(os.environ.get("MINIVILLE_DB", "data/miniville.db"))

SCHEMA = """
PRAGMA journal_mode = WAL;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

-- Static persona facts (from the dataset + generated attributes)
CREATE TABLE IF NOT EXISTS agents (
    id INTEGER PRIMARY KEY,
    uuid TEXT UNIQUE,
    name TEXT NOT NULL,
    sex TEXT,
    age INTEGER,
    birth_year INTEGER,
    birth_day INTEGER,
    marital_status TEXT,
    education_level TEXT,
    occupation TEXT,
    origin_city TEXT,
    origin_state TEXT,
    persona TEXT,
    professional_persona TEXT,
    hobbies_json TEXT,
    skills_json TEXT,
    traits_json TEXT,
    household_id INTEGER,
    home_place_id INTEGER,
    work_place_id INTEGER,
    alive INTEGER NOT NULL DEFAULT 1,
    is_child INTEGER NOT NULL DEFAULT 0,
    -- what the town thinks of them, accrued from the ledger (reputation.py)
    standing INTEGER NOT NULL DEFAULT 0,
    -- tradition parsed from the persona's cultural background (groups.py)
    faith TEXT,
    favorite_place_id INTEGER,
    parent_a_id INTEGER,
    parent_b_id INTEGER
);

-- Mutable per-agent state, updated every tick
CREATE TABLE IF NOT EXISTS agent_state (
    agent_id INTEGER PRIMARY KEY REFERENCES agents(id),
    energy REAL NOT NULL DEFAULT 80,
    hunger REAL NOT NULL DEFAULT 80,
    social REAL NOT NULL DEFAULT 60,
    fun REAL NOT NULL DEFAULT 60,
    stress REAL NOT NULL DEFAULT 20,
    vitality REAL NOT NULL DEFAULT 60,
    money_cents INTEGER NOT NULL DEFAULT 500000,
    mood TEXT NOT NULL DEFAULT 'content',
    place_id INTEGER,
    activity TEXT NOT NULL DEFAULT 'idle'
);

CREATE TABLE IF NOT EXISTS households (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    home_place_id INTEGER,
    tradition TEXT
);

CREATE TABLE IF NOT EXISTS places (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,          -- home | workplace | public | civic
    district TEXT NOT NULL,
    capacity INTEGER NOT NULL DEFAULT 40,
    open_tick INTEGER NOT NULL DEFAULT 0,   -- tick-of-day opens (0-47)
    close_tick INTEGER NOT NULL DEFAULT 47, -- tick-of-day closes
    tags TEXT NOT NULL DEFAULT '[]'
);

CREATE TABLE IF NOT EXISTS jobs (
    agent_id INTEGER PRIMARY KEY REFERENCES agents(id),
    place_id INTEGER NOT NULL,
    role TEXT NOT NULL,
    wage_cents INTEGER NOT NULL,
    shift_start INTEGER NOT NULL,   -- tick-of-day
    shift_end INTEGER NOT NULL,
    work_days INTEGER NOT NULL DEFAULT 62,  -- bitmask Mon..Sun, 62 = Mon-Fri
    -- a career, not just a post: tenure earns rank and a little more money
    started_tick INTEGER,
    rank INTEGER NOT NULL DEFAULT 0,        -- 0 worker, 1 senior, 2 manager
    base_wage_cents INTEGER                 -- what the post started at, so the
                                            -- seniority rise can be capped
);

-- Current-day plan (rebuilt each day): agent_id -> tick -> place_id
CREATE TABLE IF NOT EXISTS plans (
    agent_id INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    place_id INTEGER NOT NULL,
    activity TEXT NOT NULL,
    PRIMARY KEY (agent_id, tick)
);

-- Relationship graph, canonical a_id < b_id
CREATE TABLE IF NOT EXISTS relationships (
    a_id INTEGER NOT NULL,
    b_id INTEGER NOT NULL,
    familiarity REAL NOT NULL DEFAULT 0,   -- 0..100, grows with contact
    affinity REAL NOT NULL DEFAULT 0,      -- -100..100, like/dislike
    romance REAL NOT NULL DEFAULT 0,       -- 0..100
    label TEXT NOT NULL DEFAULT 'stranger',
    interactions INTEGER NOT NULL DEFAULT 0,
    last_met_tick INTEGER NOT NULL DEFAULT -1,
    PRIMARY KEY (a_id, b_id)
);

-- Append-only event ledger; data_json holds structured payload
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tick INTEGER NOT NULL,
    day INTEGER NOT NULL,
    kind TEXT NOT NULL,
    place_id INTEGER,
    a_id INTEGER,
    b_id INTEGER,
    importance INTEGER NOT NULL DEFAULT 1,  -- 1 trivial .. 5 historic
    data TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS idx_events_day ON events(day);
CREATE INDEX IF NOT EXISTS idx_events_agents ON events(a_id, b_id);
CREATE INDEX IF NOT EXISTS idx_events_kind ON events(kind);
CREATE INDEX IF NOT EXISTS idx_events_json_tag ON events(json_extract(data, '$.tag')) WHERE json_extract(data, '$.tag') IS NOT NULL;

CREATE TABLE IF NOT EXISTS chronicle (
    day INTEGER PRIMARY KEY,
    text TEXT NOT NULL
);

-- Authored prose per day, written by an LLM narrator (in-session agent,
-- local Ollama, or HF inference). source tags who wrote it.
CREATE TABLE IF NOT EXISTS narratives (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day INTEGER NOT NULL,
    source TEXT NOT NULL,
    text TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_narratives_day ON narratives(day);

-- Temporary agent conditions (illness etc.) that override plans
CREATE TABLE IF NOT EXISTS conditions (
    agent_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    until_tick INTEGER NOT NULL,
    PRIMARY KEY (agent_id, kind)
);

-- Per-resident memory stream (Generative Agents pattern). embedding is an
-- optional packed float32 vector used for relevance scoring at retrieval time.
CREATE TABLE IF NOT EXISTS memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    day INTEGER NOT NULL,
    kind TEXT NOT NULL DEFAULT 'event',
    text TEXT NOT NULL,
    importance INTEGER NOT NULL DEFAULT 1,
    embedding BLOB
);
CREATE INDEX IF NOT EXISTS idx_memories_agent ON memories(agent_id, tick);
CREATE INDEX IF NOT EXISTS idx_memories_day ON memories(day);

-- household membership is queried per household (rent, downsizing,
-- adoption): at thousands of households each unindexed lookup is a full
-- agents scan, which made weekly rent the slowest tick in the engine
CREATE INDEX IF NOT EXISTS idx_agents_household ON agents(household_id);
CREATE INDEX IF NOT EXISTS idx_agents_home ON agents(home_place_id);
CREATE INDEX IF NOT EXISTS idx_jobs_place ON jobs(place_id);
CREATE INDEX IF NOT EXISTS idx_places_kind_district ON places(kind, district);
CREATE INDEX IF NOT EXISTS idx_agent_state_place ON agent_state(place_id);
CREATE INDEX IF NOT EXISTS idx_relationships_b ON relationships(b_id);

-- Weekly newspaper front pages, distilled from the chronicle
CREATE TABLE IF NOT EXISTS newspapers (
    week INTEGER PRIMARY KEY,
    text TEXT NOT NULL,
    created_tick INTEGER NOT NULL DEFAULT 0,
    publisher_id INTEGER REFERENCES agents(id),
    editor_id INTEGER REFERENCES agents(id),
    editorial_line TEXT NOT NULL DEFAULT 'community',
    editorial_basis TEXT NOT NULL DEFAULT 'independent local paper',
    credibility REAL NOT NULL DEFAULT 1.0,
    claims_json TEXT NOT NULL DEFAULT '[]'
);

-- The Gazette is owned and edited by residents, not a neutral oracle. The
-- paper can have a bias; the event ledger and observer record remain truth.
CREATE TABLE IF NOT EXISTS newspaper_profile (
    id INTEGER PRIMARY KEY CHECK (id=1),
    publisher_id INTEGER REFERENCES agents(id),
    editor_id INTEGER REFERENCES agents(id),
    founded_tick INTEGER NOT NULL DEFAULT 0,
    editorial_line TEXT NOT NULL DEFAULT 'community',
    editorial_basis TEXT NOT NULL DEFAULT 'independent local paper',
    credibility REAL NOT NULL DEFAULT 1.0
);
CREATE TABLE IF NOT EXISTS newspaper_claims (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    week INTEGER NOT NULL REFERENCES newspapers(week),
    event_id INTEGER NOT NULL REFERENCES events(id),
    publisher_id INTEGER REFERENCES agents(id),
    claim TEXT NOT NULL,
    truth INTEGER NOT NULL DEFAULT 0,
    correction TEXT
);
CREATE INDEX IF NOT EXISTS idx_newspaper_claims_week ON newspaper_claims(week);
CREATE UNIQUE INDEX IF NOT EXISTS idx_newspaper_claim_event
    ON newspaper_claims(week, event_id);

-- Open favors owed between residents (small-town IOUs)
CREATE TABLE IF NOT EXISTS debts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    debtor_id INTEGER NOT NULL,
    creditor_id INTEGER NOT NULL,
    kind TEXT NOT NULL,
    created_tick INTEGER NOT NULL,
    repaid_tick INTEGER
);
CREATE INDEX IF NOT EXISTS idx_debts_open ON debts(debtor_id, creditor_id)
    WHERE repaid_tick IS NULL;

-- One row per town business (every non-home venue). Commercial businesses live
-- or die on customer traffic; public-service venues are funded by the town.
CREATE TABLE IF NOT EXISTS businesses (
    place_id INTEGER PRIMARY KEY REFERENCES places(id),
    status TEXT NOT NULL DEFAULT 'open',       -- open | closed
    balance_cents INTEGER NOT NULL DEFAULT 0,  -- running profit/loss
    revenue_today INTEGER NOT NULL DEFAULT 0,
    payroll_today INTEGER NOT NULL DEFAULT 0,
    traffic_today INTEGER NOT NULL DEFAULT 0,
    ema_traffic REAL NOT NULL DEFAULT 0,       -- 14-day moving average
    revenue_total INTEGER NOT NULL DEFAULT 0,
    payroll_total INTEGER NOT NULL DEFAULT 0,
    price_index REAL NOT NULL DEFAULT 1.0,     -- drifts up when the business bleeds
    opened_tick INTEGER NOT NULL DEFAULT 0,
    closed_tick INTEGER,
    reopen_day INTEGER,                        -- set by shocks; overrides closed_tick math
    last_settled_day INTEGER NOT NULL DEFAULT -1
);

-- The town's affiliations: congregations, clubs, unions, societies. The
-- relationships table is pairwise and households are private; a group is the
-- missing layer that turns a set of residents into a *society* — who you
-- gather with, who your people are.
CREATE TABLE IF NOT EXISTS groups (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    kind TEXT NOT NULL,                 -- congregation | club | union
    venue_id INTEGER REFERENCES places(id),
    meets_day INTEGER,                  -- 0=Mon .. 6=Sun, NULL = no fixed day
    meets_tick INTEGER,                 -- tick-of-day it gathers
    founded_tick INTEGER NOT NULL DEFAULT 0,
    standing INTEGER NOT NULL DEFAULT 0
);
CREATE TABLE IF NOT EXISTS memberships (
    group_id INTEGER NOT NULL REFERENCES groups(id),
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    role TEXT NOT NULL DEFAULT 'member', -- founder | officer | member
    joined_tick INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (group_id, agent_id)
);
CREATE INDEX IF NOT EXISTS idx_memberships_agent ON memberships(agent_id);

-- The town council. Politics that does not move the world is decoration, so
-- every motion a council passes here changes a number the economy actually
-- reads (the levy, the dividend, rent, the wage floor).
CREATE TABLE IF NOT EXISTS council (
    seat INTEGER PRIMARY KEY,               -- 1..SEATS
    agent_id INTEGER REFERENCES agents(id),
    elected_tick INTEGER NOT NULL,
    district TEXT,
    backers INTEGER NOT NULL DEFAULT 0,
    backers_wallet INTEGER NOT NULL DEFAULT 0,   -- median wallet of their voters
    backers_unemployed REAL NOT NULL DEFAULT 0   -- share of their voters out of work
);
CREATE TABLE IF NOT EXISTS elections (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tick INTEGER NOT NULL,
    day INTEGER NOT NULL,
    turnout INTEGER NOT NULL,
    summary TEXT NOT NULL,
    endorsements_json TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS motions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    tick INTEGER NOT NULL,
    day INTEGER NOT NULL,
    policy TEXT NOT NULL,
    direction INTEGER NOT NULL,             -- +1 raise, -1 lower
    value REAL NOT NULL,                    -- the value it would set
    passed INTEGER NOT NULL,
    votes_for INTEGER NOT NULL,
    votes_against INTEGER NOT NULL,
    support REAL NOT NULL DEFAULT 0,        -- town opinion when the vote was held
    press_swing INTEGER NOT NULL DEFAULT 0  -- 1 if opinion changed the outcome
);

-- The town's opinion on each lever the council can pull, in [-1, 1]: support
-- for raising it. Moved weekly by press.update from the town's own conditions
-- and by what the Gazette prints (see press.py). Opinion is what a councillor
-- weighs against their own district's interest.
CREATE TABLE IF NOT EXISTS opinion (
    policy TEXT PRIMARY KEY,
    support REAL NOT NULL DEFAULT 0
);

-- Organized conflict: a group withdrawing its custom from a venue. The
-- consequence is economic — the boycott's members stop spending there, its
-- traffic decays and it can fail — so a grudge can close a business.
CREATE TABLE IF NOT EXISTS boycotts (
    group_id INTEGER NOT NULL REFERENCES groups(id),
    place_id INTEGER NOT NULL REFERENCES places(id),
    started_day INTEGER NOT NULL,
    until_day INTEGER NOT NULL,
    reason TEXT,
    PRIMARY KEY (group_id, place_id)
);

-- The town's own purse. Weekly rent and the non-rebated part of the business
-- levy flow in; public-service payroll (hospital, school, town hall, library,
-- church, park) flows out. Before this existed, rent was destroyed outright
-- and public wages were minted, so the money supply drained about 8% every
-- two months and the wage index deflated with it.
CREATE TABLE IF NOT EXISTS town_account (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    balance_cents INTEGER NOT NULL DEFAULT 0
);
INSERT OR IGNORE INTO town_account(id, balance_cents) VALUES (1, 0);

-- Daily economic time series, written once per simulated day
CREATE TABLE IF NOT EXISTS economy_days (
    day INTEGER PRIMARY KEY,
    revenue_cents INTEGER NOT NULL DEFAULT 0,
    payroll_cents INTEGER NOT NULL DEFAULT 0,
    rent_cents INTEGER NOT NULL DEFAULT 0,
    spending_cents INTEGER NOT NULL DEFAULT 0,
    money_supply_cents INTEGER NOT NULL DEFAULT 0,
    unemployment_bp INTEGER NOT NULL DEFAULT 0,   -- basis points
    businesses_open INTEGER NOT NULL DEFAULT 0,
    businesses_closed INTEGER NOT NULL DEFAULT 0,
    wage_index REAL NOT NULL DEFAULT 1.0
);

-- Household rent arrears, so a family can miss one payment before downsizing
CREATE TABLE IF NOT EXISTS rent_arrears (
    household_id INTEGER PRIMARY KEY REFERENCES households(id),
    missed_payments INTEGER NOT NULL DEFAULT 0,
    last_missed_day INTEGER NOT NULL DEFAULT -1
);

-- Operator-injected shocks (god mode). A row is written when the shock is
-- injected; applied flips once it has landed. detail holds per-kind payload
-- (festival window, reopen day for disasters).

-- Personal ambitions: forward-looking life goals pursued by adults (ambitions.py)
CREATE TABLE IF NOT EXISTS ambitions (
    agent_id INTEGER PRIMARY KEY REFERENCES agents(id),
    kind TEXT NOT NULL,
    started_tick INTEGER NOT NULL DEFAULT 0,
    baseline_value INTEGER NOT NULL DEFAULT 0,
    target_value INTEGER NOT NULL DEFAULT 1,
    progress REAL NOT NULL DEFAULT 0.0,
    status TEXT NOT NULL DEFAULT 'active',
    completed_tick INTEGER
);
CREATE INDEX IF NOT EXISTS idx_ambitions_status ON ambitions(status, kind);

-- Intergenerational mentorships & craft apprenticeships (mentorship.py)
CREATE TABLE IF NOT EXISTS mentorships (
    apprentice_id INTEGER PRIMARY KEY REFERENCES agents(id),
    mentor_id INTEGER NOT NULL REFERENCES agents(id),
    craft TEXT NOT NULL,
    venue_id INTEGER REFERENCES places(id),
    started_tick INTEGER NOT NULL DEFAULT 0,
    lessons INTEGER NOT NULL DEFAULT 0,
    target_lessons INTEGER NOT NULL DEFAULT 5,
    status TEXT NOT NULL DEFAULT 'active',
    graduated_tick INTEGER
);
CREATE INDEX IF NOT EXISTS idx_mentorships_mentor ON mentorships(mentor_id, status);

-- Personal keepsakes, craftsman works & family heirlooms (keepsakes.py)
CREATE TABLE IF NOT EXISTS keepsakes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    kind TEXT NOT NULL,
    craft TEXT NOT NULL,
    creator_id INTEGER NOT NULL REFERENCES agents(id),
    owner_id INTEGER NOT NULL REFERENCES agents(id),
    venue_id INTEGER REFERENCES places(id),
    created_tick INTEGER NOT NULL DEFAULT 0,
    generations INTEGER NOT NULL DEFAULT 0,
    appreciations INTEGER NOT NULL DEFAULT 0,
    history_json TEXT NOT NULL DEFAULT '[]'
);
CREATE INDEX IF NOT EXISTS idx_keepsakes_owner ON keepsakes(owner_id);
CREATE INDEX IF NOT EXISTS idx_keepsakes_creator ON keepsakes(creator_id);

-- District neighborhood watch & social cohesion (neighborhood.py)
CREATE TABLE IF NOT EXISTS district_watch (
    district TEXT PRIMARY KEY,
    vigilance REAL NOT NULL DEFAULT 0.1,
    cohesion REAL NOT NULL DEFAULT 0.5,
    last_event_day INTEGER NOT NULL DEFAULT -1,
    last_event_kind TEXT
);

-- Personal diaries & out-of-town hometown correspondence (correspondence.py)
CREATE TABLE IF NOT EXISTS diary_entries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id INTEGER NOT NULL REFERENCES agents(id),
    tick INTEGER NOT NULL,
    day INTEGER NOT NULL,
    kind TEXT NOT NULL,
    origin TEXT,
    entry TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_diary_agent ON diary_entries(agent_id, day DESC);

-- Seasonal town competitions & Blue-Ribbon craft fairs (competitions.py)
CREATE TABLE IF NOT EXISTS competitions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    day INTEGER NOT NULL,
    tick INTEGER NOT NULL,
    title TEXT NOT NULL,
    category TEXT NOT NULL,
    venue_id INTEGER REFERENCES places(id),
    winner_id INTEGER NOT NULL REFERENCES agents(id),
    runner_up_id INTEGER REFERENCES agents(id),
    entrants INTEGER NOT NULL DEFAULT 0,
    prize_cents INTEGER NOT NULL DEFAULT 0,
    winning_work TEXT
);
CREATE INDEX IF NOT EXISTS idx_competitions_day ON competitions(day DESC);
CREATE INDEX IF NOT EXISTS idx_competitions_winner ON competitions(winner_id);

-- Civic projects, participatory petitions & durable town landmarks (civic_projects.py)
CREATE TABLE IF NOT EXISTS civic_projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    key TEXT UNIQUE NOT NULL,
    title TEXT NOT NULL,
    district TEXT NOT NULL,
    venue_id INTEGER REFERENCES places(id),
    sponsor_id INTEGER REFERENCES agents(id),
    target_cents INTEGER NOT NULL DEFAULT 35000,
    funded_cents INTEGER NOT NULL DEFAULT 0,
    volunteer_hours INTEGER NOT NULL DEFAULT 0,
    target_hours INTEGER NOT NULL DEFAULT 8,
    status TEXT NOT NULL DEFAULT 'proposed',
    started_tick INTEGER NOT NULL DEFAULT 0,
    completed_tick INTEGER,
    benefit TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS shocks (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,              -- closure | fire | festival
    place_id INTEGER,
    day INTEGER NOT NULL,            -- day index the shock lands on
    tick INTEGER NOT NULL,           -- tick it was injected at
    applied INTEGER NOT NULL DEFAULT 0,
    detail TEXT NOT NULL DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS pets (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    household_id  INTEGER NOT NULL UNIQUE REFERENCES households(id),
    owner_id      INTEGER REFERENCES agents(id),
    name          TEXT NOT NULL,
    species       TEXT NOT NULL,
    breed         TEXT NOT NULL,
    quirk         TEXT NOT NULL,
    adopted_tick  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pets_owner ON pets(owner_id);

CREATE TABLE IF NOT EXISTS market_trades (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           INTEGER NOT NULL,
    tick          INTEGER NOT NULL,
    seller_id     INTEGER REFERENCES agents(id),
    buyer_id      INTEGER REFERENCES agents(id),
    keepsake_id   INTEGER REFERENCES keepsakes(id),
    item_title    TEXT NOT NULL,
    price_cents   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_market_trades_day ON market_trades(day);

CREATE TABLE IF NOT EXISTS town_eras (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    start_day     INTEGER NOT NULL,
    end_day       INTEGER NOT NULL,
    name          TEXT NOT NULL,
    theme         TEXT NOT NULL,
    summary       TEXT NOT NULL
);


CREATE TABLE IF NOT EXISTS radio_broadcasts (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           INTEGER NOT NULL,
    tick          INTEGER NOT NULL,
    host_id       INTEGER REFERENCES agents(id),
    guest_id      INTEGER REFERENCES agents(id),
    show_kind     TEXT NOT NULL,
    title         TEXT NOT NULL,
    transcript    TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_radio_broadcasts_day ON radio_broadcasts(day);

CREATE TABLE IF NOT EXISTS guilds (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    craft              TEXT NOT NULL UNIQUE,
    name               TEXT NOT NULL,
    hall_place_id      INTEGER REFERENCES places(id),
    master_id          INTEGER REFERENCES agents(id),
    members_count      INTEGER NOT NULL DEFAULT 0,
    patronage_cents    INTEGER NOT NULL DEFAULT 0,
    masterpieces_count INTEGER NOT NULL DEFAULT 0,
    founded_tick       INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS guild_members (
    guild_id      INTEGER NOT NULL REFERENCES guilds(id),
    agent_id      INTEGER NOT NULL REFERENCES agents(id),
    rank          TEXT NOT NULL DEFAULT 'journeyman',
    joined_tick   INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (guild_id, agent_id)
);
CREATE INDEX IF NOT EXISTS idx_guild_members_agent ON guild_members(agent_id);

CREATE TABLE IF NOT EXISTS harvest_coops (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           INTEGER NOT NULL,
    tick          INTEGER NOT NULL,
    season        TEXT NOT NULL,
    grower_id     INTEGER REFERENCES agents(id),
    recipient_id  INTEGER REFERENCES agents(id),
    produce_item  TEXT NOT NULL,
    kind          TEXT NOT NULL DEFAULT 'sale',
    price_cents   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_harvest_coops_day ON harvest_coops(day);

CREATE TABLE IF NOT EXISTS sports_matches (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    day           INTEGER NOT NULL,
    tick          INTEGER NOT NULL,
    season        TEXT NOT NULL,
    sport         TEXT NOT NULL,
    home_district TEXT NOT NULL,
    away_district TEXT NOT NULL,
    home_score    INTEGER NOT NULL DEFAULT 0,
    away_score    INTEGER NOT NULL DEFAULT 0,
    mvp_id        INTEGER REFERENCES agents(id),
    purse_cents   INTEGER NOT NULL DEFAULT 0,
    summary       TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sports_matches_day ON sports_matches(day);


CREATE TABLE IF NOT EXISTS fire_brigade (
    agent_id          INTEGER PRIMARY KEY REFERENCES agents(id),
    district          TEXT NOT NULL,
    role              TEXT NOT NULL DEFAULT 'volunteer',
    drills_completed  INTEGER NOT NULL DEFAULT 0,
    rescues_count     INTEGER NOT NULL DEFAULT 0,
    joined_tick       INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_fire_brigade_district ON fire_brigade(district);

CREATE TABLE IF NOT EXISTS book_club_selections (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    title             TEXT NOT NULL,
    author_id         INTEGER REFERENCES agents(id),
    selector_id       INTEGER REFERENCES agents(id),
    venue_id          INTEGER REFERENCES places(id),
    readers_count     INTEGER NOT NULL DEFAULT 0,
    royalty_cents     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_book_club_day ON book_club_selections(day);

CREATE TABLE IF NOT EXISTS home_renovations (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    household_id      INTEGER NOT NULL REFERENCES households(id),
    home_place_id     INTEGER NOT NULL REFERENCES places(id),
    builder_id        INTEGER REFERENCES agents(id),
    upgrade_kind      TEXT NOT NULL,
    title             TEXT NOT NULL,
    cost_cents        INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_home_renovations_hh ON home_renovations(household_id);

CREATE TABLE IF NOT EXISTS time_capsules (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    honouree_id       INTEGER REFERENCES agents(id),
    theme             TEXT NOT NULL,
    items_json        TEXT NOT NULL DEFAULT '[]',
    honorarium_cents  INTEGER NOT NULL DEFAULT 0
);


CREATE TABLE IF NOT EXISTS theater_productions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    title             TEXT NOT NULL,
    playwright_id     INTEGER REFERENCES agents(id),
    lead_actor_id     INTEGER REFERENCES agents(id),
    venue_id          INTEGER REFERENCES places(id),
    audience_count    INTEGER NOT NULL DEFAULT 0,
    box_office_cents  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_theater_day ON theater_productions(day);

CREATE TABLE IF NOT EXISTS tool_library_loans (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    steward_id        INTEGER REFERENCES agents(id),
    borrower_id       INTEGER REFERENCES agents(id),
    item_kind         TEXT NOT NULL,
    item_name         TEXT NOT NULL,
    endowment_cents   INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_tool_loans_day ON tool_library_loans(day);

CREATE TABLE IF NOT EXISTS historical_plaques (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    place_id          INTEGER REFERENCES places(id),
    honouree_id       INTEGER REFERENCES agents(id),
    title             TEXT NOT NULL,
    inscription       TEXT NOT NULL,
    tours_count       INTEGER NOT NULL DEFAULT 1,
    tip_cents         INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS sabbaticals (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    tick              INTEGER NOT NULL,
    scholar_id        INTEGER REFERENCES agents(id),
    kind              TEXT NOT NULL,
    title             TEXT NOT NULL,
    venue_id          INTEGER REFERENCES places(id),
    attendees_count   INTEGER NOT NULL DEFAULT 0,
    stipend_cents     INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_sabbaticals_day ON sabbaticals(day);

CREATE TABLE IF NOT EXISTS weather_days (
    day        INTEGER PRIMARY KEY,
    condition  TEXT NOT NULL,
    temp_f     INTEGER NOT NULL,
    severity   INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS loans (
    id                   INTEGER PRIMARY KEY AUTOINCREMENT,
    lender_id            INTEGER NOT NULL REFERENCES agents(id),
    borrower_id          INTEGER NOT NULL REFERENCES agents(id),
    place_id             INTEGER REFERENCES places(id),
    principal_cents      INTEGER NOT NULL,
    remaining_cents      INTEGER NOT NULL,
    weekly_payment_cents INTEGER NOT NULL,
    started_tick         INTEGER NOT NULL DEFAULT 0,
    missed_weeks         INTEGER NOT NULL DEFAULT 0,
    status               TEXT NOT NULL DEFAULT 'active',
    closed_tick          INTEGER
);
CREATE INDEX IF NOT EXISTS idx_loans_status ON loans(status);

CREATE TABLE IF NOT EXISTS story_arcs (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    kind               TEXT NOT NULL,
    title              TEXT NOT NULL,
    primary_agent_id   INTEGER REFERENCES agents(id),
    secondary_agent_id INTEGER REFERENCES agents(id),
    place_id           INTEGER REFERENCES places(id),
    started_day        INTEGER NOT NULL,
    last_day           INTEGER NOT NULL,
    status             TEXT NOT NULL DEFAULT 'active',
    chapters_json      TEXT NOT NULL DEFAULT '[]',
    heat               INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS idx_story_arcs_status ON story_arcs(status, heat DESC);

CREATE TABLE IF NOT EXISTS festivals (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    season             TEXT NOT NULL,
    year               INTEGER NOT NULL,
    name               TEXT NOT NULL,
    venue_id           INTEGER REFERENCES places(id),
    start_day          INTEGER NOT NULL,
    end_day            INTEGER NOT NULL,
    status             TEXT NOT NULL DEFAULT 'active',
    attendance_count   INTEGER NOT NULL DEFAULT 0,
    revenue_cents      INTEGER NOT NULL DEFAULT 0,
    winner_agent_id    INTEGER REFERENCES agents(id),
    winner_business_id INTEGER REFERENCES places(id),
    weather_note       TEXT NOT NULL DEFAULT '',
    summary            TEXT NOT NULL DEFAULT '',
    UNIQUE(season, year)
);
CREATE INDEX IF NOT EXISTS idx_festivals_days ON festivals(start_day, end_day);
CREATE INDEX IF NOT EXISTS idx_festivals_status ON festivals(status);

CREATE TABLE IF NOT EXISTS museum_exhibits (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    day_curated        INTEGER NOT NULL,
    year_curated       INTEGER NOT NULL,
    category           TEXT NOT NULL,
    title              TEXT NOT NULL,
    description        TEXT NOT NULL,
    donor_agent_id     INTEGER REFERENCES agents(id),
    subject_agent_id   INTEGER REFERENCES agents(id),
    place_id           INTEGER REFERENCES places(id),
    visitors_count     INTEGER NOT NULL DEFAULT 0,
    featured           INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_museum_exhibits_day ON museum_exhibits(day_curated DESC);

CREATE TABLE IF NOT EXISTS museum_days (
    day                 INTEGER PRIMARY KEY,
    visitors            INTEGER NOT NULL DEFAULT 0,
    donations_cents     INTEGER NOT NULL DEFAULT 0,
    weather_condition   TEXT NOT NULL DEFAULT 'clear',
    featured_exhibit_id INTEGER REFERENCES museum_exhibits(id)
);

CREATE TABLE IF NOT EXISTS market_days (
    day          INTEGER PRIMARY KEY,
    cpi_index    REAL,
    food_mult    REAL,
    dining_mult  REAL,
    goods_mult   REAL,
    leisure_mult REAL,
    driver_note  TEXT
);

CREATE TABLE IF NOT EXISTS transit_days (
    day                INTEGER PRIMARY KEY,
    total_rides        INTEGER NOT NULL DEFAULT 0,
    storm_rides        INTEGER NOT NULL DEFAULT 0,
    fare_revenue_cents INTEGER NOT NULL DEFAULT 0,
    on_time_pct        REAL NOT NULL DEFAULT 100.0,
    top_route          TEXT NOT NULL DEFAULT '',
    driver_agent_id    INTEGER REFERENCES agents(id),
    note               TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS town_awards (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    day                   INTEGER NOT NULL,
    year                  INTEGER NOT NULL,
    season                TEXT NOT NULL,
    category              TEXT NOT NULL,
    recipient_agent_id    INTEGER REFERENCES agents(id),
    recipient_business_id INTEGER REFERENCES places(id),
    stipend_cents         INTEGER NOT NULL DEFAULT 0,
    citation              TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_town_awards_day ON town_awards(day DESC);

CREATE TABLE IF NOT EXISTS potlucks (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER,
    year            INTEGER,
    district        TEXT,
    host_agent_id   INTEGER,
    venue_name      TEXT,
    theme           TEXT,
    signature_dish  TEXT,
    attendees_count INTEGER,
    supply_cents    INTEGER,
    weather_mode    TEXT,
    summary         TEXT
);
CREATE INDEX IF NOT EXISTS idx_potlucks_day ON potlucks(day);

CREATE TABLE IF NOT EXISTS town_expansions (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    day                 INTEGER NOT NULL,
    year                INTEGER NOT NULL,
    district            TEXT NOT NULL,
    kind                TEXT NOT NULL,
    place_id            INTEGER REFERENCES places(id),
    place_name          TEXT NOT NULL,
    cost_cents          INTEGER NOT NULL DEFAULT 0,
    sponsor_name        TEXT NOT NULL DEFAULT '',
    builders_paid_cents INTEGER NOT NULL DEFAULT 0,
    status              TEXT NOT NULL DEFAULT 'completed',
    summary             TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_town_expansions_day ON town_expansions(day DESC);

CREATE TABLE IF NOT EXISTS regional_days (
    day                INTEGER PRIMARY KEY,
    sister_town        TEXT NOT NULL,
    visitors_count     INTEGER NOT NULL DEFAULT 0,
    trade_volume_cents INTEGER NOT NULL DEFAULT 0,
    customs_cents      INTEGER NOT NULL DEFAULT 0,
    top_export         TEXT NOT NULL,
    top_import         TEXT NOT NULL,
    envoy_agent_id     INTEGER REFERENCES agents(id),
    summary            TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS home_deeds (
    place_id          INTEGER PRIMARY KEY,
    owner_agent_id    INTEGER,
    surname           TEXT,
    acquired_day      INTEGER,
    price_cents       INTEGER,
    mortgage_cents    INTEGER,
    renovations_count INTEGER,
    generation        INTEGER,
    note              TEXT
);

CREATE TABLE IF NOT EXISTS court_cases (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    kind              TEXT NOT NULL,
    plaintiff_id      INTEGER REFERENCES agents(id),
    defendant_id      INTEGER REFERENCES agents(id),
    judge_id          INTEGER REFERENCES agents(id),
    jury_count        INTEGER NOT NULL DEFAULT 3,
    verdict           TEXT NOT NULL,
    restitution_cents INTEGER NOT NULL DEFAULT 0,
    fine_cents        INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_court_cases_day ON court_cases(day DESC);

CREATE TABLE IF NOT EXISTS life_chapters (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    agent_id      INTEGER NOT NULL REFERENCES agents(id),
    arc_type      TEXT NOT NULL,
    title         TEXT NOT NULL,
    stage         INTEGER NOT NULL DEFAULT 1,
    max_stage     INTEGER NOT NULL DEFAULT 3,
    status        TEXT NOT NULL DEFAULT 'active',
    started_day   INTEGER NOT NULL,
    updated_day   INTEGER NOT NULL,
    completed_day INTEGER,
    progress_note TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_life_chapters_agent ON life_chapters(agent_id, status);
CREATE INDEX IF NOT EXISTS idx_life_chapters_status ON life_chapters(status, updated_day DESC);

CREATE TABLE IF NOT EXISTS chapters_days (
    day INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS utility_days (
    day               INTEGER PRIMARY KEY,
    demand_mw         REAL,
    supply_mw         REAL,
    renewable_pct     REAL,
    grid_status       TEXT,
    outage_district   TEXT,
    maintenance_cents INTEGER,
    rebate_cents      INTEGER,
    note              TEXT
);

CREATE TABLE IF NOT EXISTS skywatch_events (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    day                 INTEGER NOT NULL,
    year                INTEGER NOT NULL,
    season              TEXT NOT NULL,
    kind                TEXT NOT NULL,
    title               TEXT NOT NULL,
    visibility          TEXT NOT NULL,
    weather_condition   TEXT NOT NULL,
    attendees_count     INTEGER NOT NULL DEFAULT 0,
    discoverer_agent_id INTEGER REFERENCES agents(id),
    host_place_id       INTEGER REFERENCES places(id),
    donation_cents      INTEGER NOT NULL DEFAULT 0,
    summary             TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_skywatch_events_day ON skywatch_events(day DESC);

CREATE TABLE IF NOT EXISTS town_recipes (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    day_created      INTEGER NOT NULL,
    year_created     INTEGER NOT NULL,
    name             TEXT NOT NULL,
    category         TEXT NOT NULL,
    creator_agent_id INTEGER REFERENCES agents(id),
    venue_id         INTEGER REFERENCES places(id),
    season           TEXT NOT NULL,
    ingredients      TEXT NOT NULL,
    fame_score       INTEGER NOT NULL DEFAULT 1,
    orders_count     INTEGER NOT NULL DEFAULT 0,
    prize_cents      INTEGER NOT NULL DEFAULT 0,
    summary          TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_town_recipes_fame ON town_recipes(fame_score DESC, orders_count DESC);

CREATE TABLE IF NOT EXISTS cuisine_days (
    day INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS music_performances (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER,
    year            INTEGER,
    ensemble_name   TEXT,
    genre           TEXT,
    leader_agent_id INTEGER,
    place_id        INTEGER,
    occasion        TEXT,
    audience_count  INTEGER,
    tips_cents      INTEGER,
    weather_mode    TEXT,
    summary         TEXT
);
CREATE INDEX IF NOT EXISTS idx_music_day ON music_performances(day);

CREATE TABLE IF NOT EXISTS relief_drives (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    day                INTEGER,
    year               INTEGER,
    trigger_kind       TEXT,
    district           TEXT,
    organizer_agent_id INTEGER,
    donors_count       INTEGER,
    recipients_count   INTEGER,
    raised_cents       INTEGER,
    distributed_cents  INTEGER,
    summary            TEXT
);
CREATE INDEX IF NOT EXISTS idx_relief_day ON relief_drives(day);

CREATE TABLE IF NOT EXISTS tabletop_ratings (
    agent_id INTEGER PRIMARY KEY REFERENCES agents(id),
    elo      INTEGER NOT NULL DEFAULT 1200,
    wins     INTEGER NOT NULL DEFAULT 0,
    losses   INTEGER NOT NULL DEFAULT 0,
    draws    INTEGER NOT NULL DEFAULT 0,
    last_day INTEGER NOT NULL DEFAULT 0
);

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
);
CREATE INDEX IF NOT EXISTS idx_tabletop_matches_day ON tabletop_matches(day DESC);

CREATE TABLE IF NOT EXISTS marina_events (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    day                INTEGER NOT NULL,
    year               INTEGER NOT NULL,
    season             TEXT NOT NULL,
    kind               TEXT NOT NULL,
    weather_condition  TEXT NOT NULL,
    status             TEXT NOT NULL,
    winner_agent_id    INTEGER REFERENCES agents(id),
    place_id           INTEGER REFERENCES places(id),
    record_label       TEXT NOT NULL DEFAULT '',
    record_value       REAL NOT NULL DEFAULT 0.0,
    dock_fees_cents    INTEGER NOT NULL DEFAULT 0,
    prize_cents        INTEGER NOT NULL DEFAULT 0,
    participants_count INTEGER NOT NULL DEFAULT 0,
    summary            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_marina_events_day ON marina_events(day DESC);

CREATE TABLE IF NOT EXISTS botany_events (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    event_kind        TEXT NOT NULL,
    crop_or_bloom     TEXT NOT NULL,
    weather_condition TEXT NOT NULL,
    keeper_agent_id   INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    jars_sold         INTEGER NOT NULL DEFAULT 0,
    revenue_cents     INTEGER NOT NULL DEFAULT 0,
    hive_health       INTEGER NOT NULL DEFAULT 85,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_botany_events_day ON botany_events(day DESC);

CREATE TABLE IF NOT EXISTS postcards (
    id                    INTEGER PRIMARY KEY AUTOINCREMENT,
    day                   INTEGER NOT NULL,
    year                  INTEGER NOT NULL,
    season                TEXT NOT NULL,
    title                 TEXT NOT NULL,
    subject_kind          TEXT NOT NULL,
    weather_condition     TEXT NOT NULL,
    photographer_agent_id INTEGER REFERENCES agents(id),
    place_id              INTEGER REFERENCES places(id),
    prints_sold           INTEGER NOT NULL DEFAULT 0,
    revenue_cents         INTEGER NOT NULL DEFAULT 0,
    published_in_gazette  INTEGER NOT NULL DEFAULT 0,
    summary               TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_postcards_day ON postcards(day DESC);

CREATE TABLE IF NOT EXISTS kiln_firings (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    year            INTEGER NOT NULL,
    season          TEXT NOT NULL,
    glaze           TEXT NOT NULL,
    form            TEXT NOT NULL,
    outcome         TEXT NOT NULL,
    potter_agent_id INTEGER REFERENCES agents(id),
    place_id        INTEGER REFERENCES places(id),
    pieces_sold     INTEGER NOT NULL DEFAULT 0,
    revenue_cents   INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_kiln_firings_day ON kiln_firings(day DESC);

CREATE TABLE IF NOT EXISTS birding_walks (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    species_spotted   TEXT NOT NULL,
    is_rare           INTEGER NOT NULL DEFAULT 0,
    total_count       INTEGER NOT NULL DEFAULT 0,
    weather_condition TEXT NOT NULL,
    mode              TEXT NOT NULL,
    guide_agent_id    INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    tips_cents        INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_birding_walks_day ON birding_walks(day DESC);

CREATE TABLE IF NOT EXISTS quilt_bees (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    day                 INTEGER NOT NULL,
    year                INTEGER NOT NULL,
    season              TEXT NOT NULL,
    pattern             TEXT NOT NULL,
    occasion            TEXT NOT NULL,
    host_agent_id       INTEGER REFERENCES agents(id),
    recipient_agent_id  INTEGER REFERENCES agents(id),
    place_id            INTEGER REFERENCES places(id),
    stitchers_count     INTEGER NOT NULL DEFAULT 0,
    fabric_kitty_cents  INTEGER NOT NULL DEFAULT 0,
    summary             TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_quilt_bees_day ON quilt_bees(day DESC);

CREATE TABLE IF NOT EXISTS film_screenings (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    title             TEXT NOT NULL,
    genre             TEXT NOT NULL,
    release_year      INTEGER NOT NULL,
    mode              TEXT NOT NULL,
    weather_condition TEXT NOT NULL,
    host_agent_id     INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    attendees_count   INTEGER NOT NULL DEFAULT 0,
    tickets_cents     INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_film_screenings_day ON film_screenings(day DESC);

CREATE TABLE IF NOT EXISTS cellar_batches (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    day            INTEGER NOT NULL,
    year           INTEGER NOT NULL,
    season         TEXT NOT NULL,
    product_name   TEXT NOT NULL,
    batch_kind     TEXT NOT NULL,
    maker_agent_id INTEGER REFERENCES agents(id),
    place_id       INTEGER REFERENCES places(id),
    jars_sold      INTEGER NOT NULL DEFAULT 0,
    revenue_cents  INTEGER NOT NULL DEFAULT 0,
    summary        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_cellar_batches_day ON cellar_batches(day DESC);

CREATE TABLE IF NOT EXISTS lantern_vigils (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    year            INTEGER NOT NULL,
    season          TEXT NOT NULL,
    occasion        TEXT NOT NULL,
    host_agent_id   INTEGER REFERENCES agents(id),
    place_id        INTEGER REFERENCES places(id),
    lanterns_count  INTEGER NOT NULL DEFAULT 0,
    craft_fee_cents INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_lantern_vigils_day ON lantern_vigils(day DESC);

CREATE TABLE IF NOT EXISTS bakery_swaps (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    day            INTEGER NOT NULL,
    year           INTEGER NOT NULL,
    season         TEXT NOT NULL,
    loaf_kind      TEXT NOT NULL,
    baker_agent_id INTEGER REFERENCES agents(id),
    place_id       INTEGER REFERENCES places(id),
    loaves_sold    INTEGER NOT NULL DEFAULT 0,
    revenue_cents  INTEGER NOT NULL DEFAULT 0,
    summary        TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_bakery_swaps_day ON bakery_swaps(day DESC);

CREATE TABLE IF NOT EXISTS bandstand_concerts (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    day                INTEGER NOT NULL,
    year               INTEGER NOT NULL,
    season             TEXT NOT NULL,
    ensemble           TEXT NOT NULL,
    mode               TEXT NOT NULL,
    weather_condition  TEXT NOT NULL,
    leader_agent_id    INTEGER REFERENCES agents(id),
    place_id           INTEGER REFERENCES places(id),
    audience_count     INTEGER NOT NULL DEFAULT 0,
    tips_cents         INTEGER NOT NULL DEFAULT 0,
    summary            TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_bandstand_concerts_day ON bandstand_concerts(day DESC);

CREATE TABLE IF NOT EXISTS repair_sessions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    featured_item     TEXT NOT NULL,
    tinkerer_agent_id INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    items_repaired    INTEGER NOT NULL DEFAULT 0,
    parts_fee_cents   INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_repair_sessions_day ON repair_sessions(day DESC);

CREATE TABLE IF NOT EXISTS bookbindery_editions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    year            INTEGER NOT NULL,
    season          TEXT NOT NULL,
    edition_title   TEXT NOT NULL,
    binder_agent_id INTEGER REFERENCES agents(id),
    place_id        INTEGER REFERENCES places(id),
    copies_sold     INTEGER NOT NULL DEFAULT 0,
    revenue_cents   INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_bookbindery_editions_day ON bookbindery_editions(day DESC);

CREATE TABLE IF NOT EXISTS skate_sessions (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    theme             TEXT NOT NULL,
    mode              TEXT NOT NULL,
    weather_condition TEXT NOT NULL,
    host_agent_id     INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    skater_count      INTEGER NOT NULL DEFAULT 0,
    tips_cents        INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_skate_sessions_day ON skate_sessions(day DESC);

CREATE TABLE IF NOT EXISTS seed_swaps (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    day              INTEGER NOT NULL,
    year             INTEGER NOT NULL,
    season           TEXT NOT NULL,
    collection_name  TEXT NOT NULL,
    curator_agent_id INTEGER REFERENCES agents(id),
    place_id         INTEGER REFERENCES places(id),
    packets_shared   INTEGER NOT NULL DEFAULT 0,
    fees_cents       INTEGER NOT NULL DEFAULT 0,
    summary          TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_seed_swaps_day ON seed_swaps(day DESC);

CREATE TABLE IF NOT EXISTS kite_meets (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    kite_style        TEXT NOT NULL,
    mode              TEXT NOT NULL,
    weather_condition TEXT NOT NULL,
    maker_agent_id    INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    flyer_count       INTEGER NOT NULL DEFAULT 0,
    revenue_cents     INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_kite_meets_day ON kite_meets(day DESC);

CREATE TABLE IF NOT EXISTS vinyl_swaps (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    year            INTEGER NOT NULL,
    season          TEXT NOT NULL,
    genre           TEXT NOT NULL,
    seller_agent_id INTEGER REFERENCES agents(id),
    place_id        INTEGER REFERENCES places(id),
    records_sold    INTEGER NOT NULL DEFAULT 0,
    revenue_cents   INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_vinyl_swaps_day ON vinyl_swaps(day DESC);

CREATE TABLE IF NOT EXISTS stargazing_nights (
    id                INTEGER PRIMARY KEY AUTOINCREMENT,
    day               INTEGER NOT NULL,
    year              INTEGER NOT NULL,
    season            TEXT NOT NULL,
    sky_target        TEXT NOT NULL,
    mode              TEXT NOT NULL,
    weather_condition TEXT NOT NULL,
    guide_agent_id    INTEGER REFERENCES agents(id),
    place_id          INTEGER REFERENCES places(id),
    viewer_count      INTEGER NOT NULL DEFAULT 0,
    tips_cents        INTEGER NOT NULL DEFAULT 0,
    summary           TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_stargazing_nights_day ON stargazing_nights(day DESC);

CREATE TABLE IF NOT EXISTS trivia_nights (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    year            INTEGER NOT NULL,
    season          TEXT NOT NULL,
    category        TEXT NOT NULL,
    winner_agent_id INTEGER REFERENCES agents(id),
    place_id        INTEGER REFERENCES places(id),
    player_count    INTEGER NOT NULL DEFAULT 0,
    pot_cents       INTEGER NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_trivia_nights_day ON trivia_nights(day DESC);

CREATE TABLE IF NOT EXISTS social_introductions (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    day             INTEGER NOT NULL,
    introducer_id   INTEGER NOT NULL REFERENCES agents(id),
    a_id            INTEGER NOT NULL REFERENCES agents(id),
    b_id            INTEGER NOT NULL REFERENCES agents(id),
    affinity_delta  REAL NOT NULL DEFAULT 0,
    summary         TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_social_intros_day ON social_introductions(day DESC);
CREATE INDEX IF NOT EXISTS idx_relationships_affinity ON relationships(a_id, affinity DESC);

CREATE TABLE IF NOT EXISTS trust_scores (
    a_id             INTEGER NOT NULL REFERENCES agents(id),
    b_id             INTEGER NOT NULL REFERENCES agents(id),
    trust            REAL NOT NULL DEFAULT 50.0,
    reliability      REAL NOT NULL DEFAULT 50.0,
    grudge           REAL NOT NULL DEFAULT 0.0,
    last_updated_day INTEGER NOT NULL DEFAULT 0,
    reason           TEXT NOT NULL DEFAULT '',
    PRIMARY KEY (a_id, b_id)
);
CREATE INDEX IF NOT EXISTS idx_trust_scores_grudge ON trust_scores(grudge DESC);
CREATE INDEX IF NOT EXISTS idx_trust_scores_trust ON trust_scores(trust DESC);

CREATE TABLE IF NOT EXISTS social_cliques (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day          INTEGER NOT NULL,
    name         TEXT NOT NULL,
    size         INTEGER NOT NULL,
    avg_affinity REAL NOT NULL DEFAULT 0.0,
    avg_trust    REAL NOT NULL DEFAULT 50.0,
    summary      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS clique_members (
    clique_id INTEGER NOT NULL REFERENCES social_cliques(id) ON DELETE CASCADE,
    agent_id  INTEGER NOT NULL REFERENCES agents(id),
    PRIMARY KEY (clique_id, agent_id)
);
CREATE INDEX IF NOT EXISTS idx_social_cliques_day ON social_cliques(day DESC);

CREATE TABLE IF NOT EXISTS gossip_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         INTEGER NOT NULL,
    source_id   INTEGER NOT NULL REFERENCES agents(id),
    subject_id  INTEGER NOT NULL REFERENCES agents(id),
    clique_id   INTEGER REFERENCES social_cliques(id),
    sentiment   TEXT NOT NULL,
    reach_count INTEGER NOT NULL DEFAULT 0,
    trust_delta REAL NOT NULL DEFAULT 0.0,
    summary     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_gossip_items_day ON gossip_items(day DESC);

CREATE TABLE IF NOT EXISTS reconciliation_truces (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    day         INTEGER NOT NULL,
    mediator_id INTEGER NOT NULL REFERENCES agents(id),
    a_id        INTEGER NOT NULL REFERENCES agents(id),
    b_id        INTEGER NOT NULL REFERENCES agents(id),
    grudge_drop REAL NOT NULL DEFAULT 0.0,
    summary     TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_reconciliation_truces_day ON reconciliation_truces(day DESC);

CREATE TABLE IF NOT EXISTS household_alliances (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day          INTEGER NOT NULL,
    hh_a_id      INTEGER NOT NULL REFERENCES households(id),
    hh_b_id      INTEGER NOT NULL REFERENCES households(id),
    bridge_links INTEGER NOT NULL DEFAULT 0,
    avg_affinity REAL NOT NULL DEFAULT 0.0,
    summary      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_household_alliances_day ON household_alliances(day DESC);

CREATE TABLE IF NOT EXISTS mutual_aid_events (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day          INTEGER NOT NULL,
    helper_id    INTEGER NOT NULL REFERENCES agents(id),
    recipient_id INTEGER NOT NULL REFERENCES agents(id),
    amount_cents INTEGER NOT NULL,
    summary      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_mutual_aid_events_day ON mutual_aid_events(day DESC);

CREATE TABLE IF NOT EXISTS clique_rivalries (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day          INTEGER NOT NULL,
    clique_a_id  INTEGER NOT NULL REFERENCES social_cliques(id),
    clique_b_id  INTEGER NOT NULL REFERENCES social_cliques(id),
    grudge_edges INTEGER NOT NULL DEFAULT 0,
    avg_grudge   REAL NOT NULL DEFAULT 0.0,
    summary      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_clique_rivalries_day ON clique_rivalries(day DESC);

CREATE TABLE IF NOT EXISTS clique_gatherings (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    day        INTEGER NOT NULL,
    clique_id  INTEGER NOT NULL REFERENCES social_cliques(id),
    place_id   INTEGER REFERENCES places(id),
    attendees  INTEGER NOT NULL DEFAULT 0,
    summary    TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_clique_gatherings_day ON clique_gatherings(day DESC);

CREATE TABLE IF NOT EXISTS household_gifts (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    day          INTEGER NOT NULL,
    giver_id     INTEGER NOT NULL REFERENCES agents(id),
    receiver_id  INTEGER NOT NULL REFERENCES agents(id),
    amount_cents INTEGER NOT NULL,
    summary      TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_household_gifts_day ON household_gifts(day DESC);

CREATE TABLE IF NOT EXISTS bond_milestones (
    a_id      INTEGER NOT NULL REFERENCES agents(id),
    b_id      INTEGER NOT NULL REFERENCES agents(id),
    day       INTEGER NOT NULL,
    avg_trust REAL    NOT NULL,
    summary   TEXT    NOT NULL DEFAULT '',
    PRIMARY KEY (a_id, b_id)
);
CREATE INDEX IF NOT EXISTS idx_bond_milestones_day ON bond_milestones(day DESC);

CREATE TABLE IF NOT EXISTS social_health_log (
    day                INTEGER PRIMARY KEY,
    avg_trust          REAL NOT NULL,
    avg_reliability    REAL NOT NULL,
    grudge_ratio       REAL NOT NULL,
    polarization_index REAL NOT NULL,
    clique_count       INTEGER NOT NULL,
    clique_coverage    REAL NOT NULL,
    cohesion_score     REAL NOT NULL
);

"""


def snapshot_to(src_path: str | Path, dest_path: str | Path) -> Path:
    """Consistent copy of a live database, WAL and all.

    The town runs in WAL mode, so a plain file copy takes the main file
    without the -wal that holds the newest commits: the copy can be missing
    recent writes or, if a checkpoint is mid-flight, corrupt ("never used"
    pages). SQLite's backup API reads through the WAL and writes a clean
    database instead. A soak copy taken right after a migration came out
    malformed this way.
    """
    src = sqlite3.connect(str(src_path))
    try:
        dest = sqlite3.connect(str(dest_path))
        try:
            src.backup(dest)
        finally:
            dest.close()
    finally:
        src.close()
    return Path(dest_path)


def connect(db_path: str | Path | None = None) -> sqlite3.Connection:
    path = Path(db_path or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA busy_timeout = 5000")  # wait for the TV stepper / other writers instead of SQLITE_BUSY
    init_db(conn)  # idempotent: keeps existing DBs up to date
    return conn


def init_db(conn: sqlite3.Connection) -> None:
    conn.executescript(SCHEMA)
    _migrate(conn)
    conn.commit()


def _has_table(conn: sqlite3.Connection, name: str) -> bool:
    return bool(conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone())


def _migrate(conn: sqlite3.Connection) -> None:
    """Guarded column migrations — safe on every connect."""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(agents)")}
    if "avatar_path" not in cols:
        # portrait path filled later by the ColONEL-KFC/ComfyUI pipeline
        conn.execute("ALTER TABLE agents ADD COLUMN avatar_path TEXT")
    if "birth_day" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN birth_day INTEGER")
    if "standing" not in cols:
        # what the town thinks of them, accrued from the ledger by reputation.py
        conn.execute("ALTER TABLE agents ADD COLUMN standing INTEGER NOT NULL DEFAULT 0")
    if "faith" not in cols:
        # derived from the persona's own cultural background (groups.py)
        conn.execute("ALTER TABLE agents ADD COLUMN faith TEXT")
    if "favorite_place_id" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN favorite_place_id INTEGER")
    if "parent_a_id" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN parent_a_id INTEGER")
    if "parent_b_id" not in cols:
        conn.execute("ALTER TABLE agents ADD COLUMN parent_b_id INTEGER")

    if _has_table(conn, "households"):
        hcols = {r["name"] for r in conn.execute("PRAGMA table_info(households)")}
        if "tradition" not in hcols:
            conn.execute("ALTER TABLE households ADD COLUMN tradition TEXT")

    if _has_table(conn, "keepsakes"):
        kcols = {r["name"] for r in conn.execute("PRAGMA table_info(keepsakes)")}
        if "venue_id" not in kcols:
            conn.execute("ALTER TABLE keepsakes ADD COLUMN venue_id INTEGER REFERENCES places(id)")
        if "appreciations" not in kcols:
            conn.execute("ALTER TABLE keepsakes ADD COLUMN appreciations INTEGER NOT NULL DEFAULT 0")

    if _has_table(conn, "agent_state"):
        scols = {r["name"] for r in conn.execute("PRAGMA table_info(agent_state)")}
        if "vitality" not in scols:
            conn.execute("ALTER TABLE agent_state ADD COLUMN vitality REAL NOT NULL DEFAULT 60.0")

    # Gazette authorship is in-world: historical editions get null bylines,
    # and the first new edition appoints an actual publisher/editor.
    if _has_table(conn, "newspapers"):
        ncols = {r["name"] for r in conn.execute("PRAGMA table_info(newspapers)")}
        if "publisher_id" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN publisher_id INTEGER")
        if "editor_id" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN editor_id INTEGER")
        if "editorial_line" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN editorial_line TEXT NOT NULL DEFAULT 'community'")
        if "editorial_basis" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN editorial_basis TEXT NOT NULL DEFAULT 'independent local paper'")
        if "credibility" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN credibility REAL NOT NULL DEFAULT 1.0")
        if "claims_json" not in ncols:
            conn.execute("ALTER TABLE newspapers ADD COLUMN claims_json TEXT NOT NULL DEFAULT '[]'")
        if "readers" not in ncols:
            # how many adults this edition reached (press.readers)
            conn.execute("ALTER TABLE newspapers ADD COLUMN readers INTEGER NOT NULL DEFAULT 0")
    if _has_table(conn, "newspaper_profile"):
        pcols = {r["name"] for r in conn.execute("PRAGMA table_info(newspaper_profile)")}
        if "editorial_basis" not in pcols:
            conn.execute("ALTER TABLE newspaper_profile ADD COLUMN editorial_basis TEXT NOT NULL DEFAULT 'independent local paper'")
        if "credibility" not in pcols:
            conn.execute("ALTER TABLE newspaper_profile ADD COLUMN credibility REAL NOT NULL DEFAULT 1.0")

    # motions remember the opinion they were decided against, and whether that
    # opinion changed the outcome (a paper with reach can carry a close vote)
    if _has_table(conn, "motions"):
        mcols = {r["name"] for r in conn.execute("PRAGMA table_info(motions)")}
        if "support" not in mcols:
            conn.execute("ALTER TABLE motions ADD COLUMN support REAL NOT NULL DEFAULT 0")
        if "press_swing" not in mcols:
            conn.execute("ALTER TABLE motions ADD COLUMN press_swing INTEGER NOT NULL DEFAULT 0")

    if _has_table(conn, "elections"):
        ecols = {r["name"] for r in conn.execute("PRAGMA table_info(elections)")}
        if "endorsements_json" not in ecols:
            conn.execute("ALTER TABLE elections ADD COLUMN endorsements_json TEXT NOT NULL DEFAULT '{}'")

    # careers: tenure and rank on the post. Existing worlds start accruing
    # tenure from now rather than instantly promoting everyone.
    if _has_table(conn, "jobs"):
        jcols = {r["name"] for r in conn.execute("PRAGMA table_info(jobs)")}
        if "started_tick" not in jcols:
            conn.execute("ALTER TABLE jobs ADD COLUMN started_tick INTEGER")
            conn.execute("UPDATE jobs SET started_tick=?",
                         (int(get_meta(conn, "tick", "0") or 0),))
        if "rank" not in jcols:
            conn.execute("ALTER TABLE jobs ADD COLUMN rank INTEGER NOT NULL DEFAULT 0")
        if "base_wage_cents" not in jcols:
            conn.execute("ALTER TABLE jobs ADD COLUMN base_wage_cents INTEGER")
            conn.execute("UPDATE jobs SET base_wage_cents = wage_cents")

    # shocks can schedule a venue's reopening day (fire repairs take as long as
    # they take, not the market's 21 days)
    if _has_table(conn, "businesses"):
        bcols = {r["name"] for r in conn.execute("PRAGMA table_info(businesses)")}
        if "reopen_day" not in bcols:
            conn.execute("ALTER TABLE businesses ADD COLUMN reopen_day INTEGER")
        if "ema_revenue" not in bcols:
            # what customers actually pay a venue a day (14-day EMA); staffing
            # is capped by it so a quiet venue cannot carry a crowd of staff
            conn.execute("ALTER TABLE businesses ADD COLUMN ema_revenue "
                         "REAL NOT NULL DEFAULT 0")
            # an existing world starts from each venue's all-time daily mean,
            # or the cap would read a zero average and gut every payroll
            if _has_table(conn, "economy_days"):
                days = conn.execute("SELECT COUNT(*) n FROM economy_days").fetchone()["n"]
                if days:
                    conn.execute("UPDATE businesses SET ema_revenue = "
                                 "CAST(revenue_total AS REAL) / ?", (days,))
        # ownership: residents own, buy and found businesses (enterprise.py)
        from .enterprise import migrate as enterprise_migrate
        enterprise_migrate(conn)

    # total money (wallets + tills + purse): the conserved quantity. The
    # wallet-only money supply moves whenever money changes hands between a
    # resident and a till or the purse, which is not a leak.
    if _has_table(conn, "economy_days"):
        ecols = {r["name"] for r in conn.execute("PRAGMA table_info(economy_days)")}
        if "total_money_cents" not in ecols:
            conn.execute("ALTER TABLE economy_days ADD COLUMN total_money_cents "
                         "INTEGER NOT NULL DEFAULT 0")

    # the economy rescalings need the meta table; hand-built or legacy DBs
    # (which the tests use) may not have it yet
    if not _has_table(conn, "meta"):
        return

    # Economy v1 rescaled wages from a toy range ($22-$90/shift) to one that
    # rent, meals and shopping can be priced against. Existing worlds keep their
    # relative position: wages and balances scale by the same factor, chosen so
    # a working household roughly covers its cost of living rather than
    # inflating. Flagged so it can only ever run once per world.
    if not get_meta(conn, "economy_v1"):
        if _has_table(conn, "jobs"):
            conn.execute("UPDATE jobs SET wage_cents = CAST(wage_cents * 2.0 AS INTEGER)")
            conn.execute(
                "UPDATE agent_state SET money_cents = MAX(0, CAST(money_cents * 2.0 AS INTEGER))")
        set_meta(conn, "economy_v1", "1")

    # Economy v2: wages are now paid for days actually worked (Mon-Fri) rather
    # than every day of the week, so a day's wage was raised by 7/5 to keep a
    # worker's weekly income — and therefore the whole balance of the town —
    # exactly where it was. Wages end up $62-$252 a day.
    if not get_meta(conn, "economy_v2"):
        if _has_table(conn, "jobs"):
            conn.execute("UPDATE jobs SET wage_cents = CAST(wage_cents * 1.4 AS INTEGER)")
        set_meta(conn, "economy_v2", "1")

    # Estates: the dead kept their wallets until mortality learned to settle
    # an estate. Whatever they still hold goes to the town purse, which pays
    # it back out as the dividend; heirs can no longer be reconstructed.
    if not get_meta(conn, "estates_v1"):
        if _has_table(conn, "agent_state") and _has_table(conn, "town_account"):
            frozen = conn.execute(
                """SELECT COALESCE(SUM(s.money_cents),0) n FROM agent_state s
                   JOIN agents a ON a.id=s.agent_id
                   WHERE a.alive=0 AND s.money_cents>0""").fetchone()["n"]
            if frozen:
                conn.execute("UPDATE town_account SET balance_cents=balance_cents+? "
                             "WHERE id=1", (frozen,))
                conn.execute(
                    """UPDATE agent_state SET money_cents=0 WHERE money_cents>0
                       AND agent_id IN (SELECT id FROM agents WHERE alive=0)""")
        set_meta(conn, "estates_v1", "1")


def get_meta(conn: sqlite3.Connection, key: str, default: str | None = None) -> str | None:
    row = conn.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return row["value"] if row else default


def set_meta(conn: sqlite3.Connection, key: str, value: str) -> None:
    conn.execute(
        "INSERT INTO meta(key,value) VALUES(?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, str(value)),
    )
