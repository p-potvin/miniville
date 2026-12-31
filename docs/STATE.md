# Miniville — project state (READ FIRST EVERY TURN)

**Entry-point rule:** Begin **every turn** by reading this file before planning or editing code. When this file grows beyond ~250 lines, move completed historical logs into `docs/STATE_ARCHIVE.md` so current state, invariants, traps, and the active roadmap stay at the top.

Last updated: Wed, 30 Dec 2026 18:22

## Current Snapshot

- **Branch:** `autodev` (current local bundle base: `8af86513cd2a1756661cd05e46ce661a1c0883aa`; **GitHub pickup cadence:** every 12h — next pickup at **Mon, 28 Dec 2026 12:00 EST**; after pickup, switch bundle base to the newly synced `origin/autodev` HEAD instead of stacking all history)
- **Live runtime:** `greencloud-panopticam` (`100.105.177.10:8751`, systemd `miniville.service`, tailnet-only behind `https://miniville.vaultwares.ca`; deploy via `deploy/deploy.sh`).
- **Latest completed milestone:** `v5.34` — 4 distinct features batch: `social_pillars_headline` (`social_influence.py`), `health_headline` (`relation_health.py`), `storylines_digest_line` (`relation_alerts.py`), and `Village pillar:` bulletin on WMNV radio (`radio.py`).
- **Test baseline:** `756 passed, 2 warnings` (`python3 -m pytest -q`).
- **Pre-existing warnings (harmless, upstream):** `anyio` `CallSpec2` (`PytestRemovedIn10Warning`), `fastapi.testclient` (`StarletteDeprecationWarning`).
- **Full historical log:** `docs/STATE_ARCHIVE.md` (1,283 lines archived through `v0.4`–`v2.86`).

## Non-Negotiable Rules & Invariants

1. **Money conservation is strict:** Every cent moved must leave one tracked balance and enter another so `SUM(agent_state.money_cents) + town_account.balance_cents` (plus business tills when applicable) stays **100% unchanged**. Never mint or burn money in social/external modules unless explicitly updating the economy accounting invariant.
2. **Low-RAM, SQLite-first architecture:** Workstation is 32GB RAM + RTX 3060. Use indexed SQLite tables and bounded `LIMIT` queries. **No** full in-memory adjacency graphs, **no** `numpy`/`networkx`, **no** heavy embeddings or LLM calls inside the simulation loop.
3. **Determinism:** Use `rng_for(seed, ...)` keyed by `(seed, tag, day/tick, ids)`. Same seed + same inputs = identical world.
4. **Cross-system cohesion > isolated helpers:** Prioritize wiring pre-existing modules together (`engine.py`, `economy.py`, `banking.py`, `courts.py`, `crime.py`, `politics.py`, `reconciliation.py`, `weather.py`, `growth.py`, `newspaper.py`, `radio.py`, `tv.py`, `trust_*`, `clique_*`, `household_*`) instead of adding standalone read-only query wrappers.
5. **Batch discipline:** Work in batches of **4 distinct, complete, tested features** on `autodev` (1 atomic commit per feature with its own focused test — NOT 1 feature split across 4 commits). Always run full `python3 -m pytest -q` (0 failures) and verify `git bundle verify` before packaging an **incremental** `.zip` (commits since the last confirmed GitHub pickup) to Google Drive folder `miniville/` — no need to keep stacking already-picked-up history.
6. **File safety:** Always check `ls src/miniville/` before creating any new module so nothing existing gets overwritten (lesson from `v2.43`).

## Known Traps & Gotchas

- **`events.emit()` & `memory.remember()` signatures:** `emit(conn, tick, kind='town_event', place_id=None, a=None, b=None, importance=..., text='...', **data)` — never pass `NOTABLE`/`MINOR` as the 3rd arg! `remember(conn, agent_id, tick, text, kind=..., importance=<int>)` expects an integer importance (lesson from `v3.03`).
- **API file path:** FastAPI routes live in `src/miniville/ui/server.py` (there is **no** `src/miniville/api.py`).
- **SQLite numeric literals:** Never use Python underscores (`100_000`) inside raw SQL strings — SQLite throws `OperationalError: unrecognized token`.
- **`marital_status` values:** Dataset uses `married_present`, `never_married`, `divorced`, `widowed`, `separated` (never `married`).
- **`events.emit()` reserved `kind` kwarg:** Don't pass `kind=` as an extra data field (it collides with the 3rd positional `kind='town_event'` parameter); use `hardship_kind=` or similar.
- **RNG import path:** `from .rng import rng_for` (there is no `miniville.util`).
- **Existing `civic_projects.py` & `civic_guarantees.py`:** Already exist; don't overwrite them.
- **No git worktrees; dev happens on `autodev`.**
- **Two agents share this repo:** Check `docs/AGENT_SYNC.md` when syncing across workstation and cloud environments.

## Active Vision & Real-Town Roadmap (from Operator, Mon, 28 Dec 2026)

Goal: **Connect everything together so Miniville runs as close as possible to a real living town.**

1. **Deep cross-system wiring:** Connect `civic_guarantees`, `trust_scores`, `reconciliation`, `banking`, `courts`, `crime`, `politics`, `economy`, and press (`newspaper`, `radio`, `tv`) into closed feedback loops (reputation affects loans, loans affect courts, courts affect trust/politics, press amplifies major events).
2. **Outside world & regional economy:** Freight convoys, weather-disrupted supply lines, commodity price pulses, regional visitors/tourism demand, and migration pressure linking into `growth.py` and `weather.py`. *(Starting in `v2.92`.)*
3. **Expanding population & individual depth:** Better lifecycle pacing, career/skill trajectories, hobbies, distinct personalities driving choices, and household wealth/mobility.
4. **Acts of god & resilience:** Expand `weather.py` and `fire_brigade.py` into cascading emergencies, utility outages, shelter coordination, mutual aid, and insurance/rebuild funds.
5. **Realistic modernization (grounded sci-fi):** Municipal microgrid/solar storage, fiber/mesh connectivity, autonomous freight shuttles, civic analytics — introduced gradually through town council budgets (`politics.py`) and `civic_projects.py`.
6. **Professional simulation standards:** Strict conservation assertions, cooldowns/hysteresis, event-sourced ledgers, bounded queries, soak-test invariants (`scripts/soak.py`, `scripts/soak_check.py`).

## Immediate Resume Queue

- **Operator priority (Mon, 28 Dec 2026):** Lean into **more hardships, friction, crises, and observer drama** (supply squeezes, brownouts, storms, feuds, scandals, crime pressure, mutual-aid heroism) — more engaging to watch than routine workdays.
- **Next candidates:**
  - Wire `civic_guarantees` standing/trust endorsements into `politics.py` elections and `newspaper.py` / `tv.py` front-page headlines.
  - Connect `crime.py` hardship offenses and `courts.py` restitution rulings with `household_solidarity` and `trust_scores`.
  - Expand `weather.py` severe events (`storm`, `blizzard`, `heatwave`) into cascading `utilities` / `fire_brigade` / `relief` responses.
  - Introduce a council-gated realistic modernization arc (`civic_projects.py` + `politics.py` microgrid / transit upgrade).
