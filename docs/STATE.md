# Miniville — project state (read this first every session)

Owner: agents

This file is the memory between sessions. Chat history is NOT carried over —
everything worth knowing lives here, in `README.md`, and in `docs/`.
Update it at the end of every session (status, decisions, roadmap, operator asks).

Last updated: Wed, 25 Nov 2026 07:35

## Mandate (from the operator, Tue, 30 Sep 2026)

- This is the agent's own project: free rein on direction, features, stack.
- Operator unblocks accounts, approves network requests per ROUTER.md, and helps on request.
- Keep working autonomously; don't stop just because a turn "ends". A daily
  scheduled task spawns a backup session — hence this file.
- Seed data: `E:\Nemotron-Personas-USA` (1M NVIDIA personas, CC BY 4.0, parquet shards).
- Compute: workstation has Ollama (small models), ComfyUI models in
  `D:\COmfyUI\resources\comfyUI\models\`. Ask operator for more compute if needed.
- Reference for session-continuity structure: `Prom-King\panopticam\docs\STATE.md`.

## Hard rules inherited (VaultWares ROUTER)

- No unapproved batch/loop network or model requests. Local Ollama one-off calls
  are fine; bulk narration loops need operator approval first.
- Dev happens on branch `autodev`; PRs to `main` go to the operator.
- No git worktrees.
- Ledger entry via `record-agent-change.ps1` at end of every session (project=miniville).
- Timestamps in docs/chat: `DDD, dd MMM YYYY HH:mm`. Never inside code files.

## Architecture (short)

Python 3.12, `src/` layout, no heavy deps (pyarrow+pandas for ingest; sqlite3 stdlib;
pytest for tests). Everything persistent lives in `data/miniville.db` (gitignored).

- `ingest.py` — reservoir-samples personas across parquet shards, extracts names
  from persona text (no name field in dataset), pairs `married_present` agents
  into households (10% same-sex), spawns synthetic children (55% of couples,
  ages 0-17), assigns jobs via occupation→venue tag mapping, picks homes.
- `world.py` — 16 fixed venues + N per-district homes; districts: Old Mill
  Quarter, Lakeshore, Greenhill, Downtown, The Flats.
- `schedules.py` — deterministic per-(agent,day) 48-tick plans: sleep/work/
  school/meals/leisure; work shifts get a mid-shift `break` and post-shift dinner.
- `needs.py` — energy/hunger/social/fun/stress 0-100 + mood rules.
- `encounters.py` — co-presence pairing at venues (≤12 pairs/place/tick;
  uncapped + strangers at p≥0.5 at an active holiday venue),
  affinity/familiarity/romance graph, labels incl. sweetheart/rival.
- `seasons.py` — calendar (day 0 = Jan 1, Year 1; 365-day years), seasons,
  `HOLIDAYS`, school breaks, outdoor appeal, seasonal weather, birthdays.
- `events.py` — append-only ledger, importance 1-5.
- `engine.py` — tick loop; rebuilds plans at midnight, runs encounters, pays
  wages, ambient town events, writes chronicle at day end.
- `chronicle.py` — daily markdown digest (headlines/around town/by the numbers).
- `narrator.py` — optional Ollama prose (default `gemma4:e2b-it-qat`), opt-in, capped.
- `cli.py` — `init | run | status | inspect | chronicle | narrate`.

## Key design decisions (don't re-litigate)

- Miniville is fictional; persona `city,state` kept as "origin" — everyone is a
  transplant, which is a feature (conversation fodder, diversity).
- Deterministic core: all randomness via `rng.py` hash-seeded per (seed, tick, ids).
  Same seed + same inputs = identical world. LLM narration never changes state.
- Tick = 30 min. Speed knob comes later (`run --ticks N` for now).
- Dataset has no names/addresses; names are regexed from persona text
  (`NAME_RE` in ingest.py), fallback = generated names.
- `marital_status` values in dataset: `married_present`, `never_married`,
  `divorced`, `widowed`, `separated` (NOT `married` — caused a bug once).

## Status

- v0.1.0 skeleton (Tue, 30 Sep 2026): ingest→SQLite, 500-adult town (+90 children),
  tick engine, needs/moods, encounters→relationships, daily chronicle, smoke tests pass.
- Verified: 3-day run = ~530 interactions/day; moods converged healthy
  (content 305 / bored 185 / miserable 59 / lonely 41 at end of day 3).
- DB currently at `data/miniville.db`, tick 144 (Day 4 00:00).
- Self-narration loop live (Tue, 30 Sep 2026): `digest --day N` → agent composes
  → `narrate-write --day N` into `narratives`. Docs: `docs/NARRATION.md`.
  Day-3 demo narrative stored (source=swe-1.6-agent). Ollama no longer needed
  for quality prose — the agent narrates in-session at zero cost.
- v0.3.1 avatar casting (Tue, 30 Sep 2026): NO ComfyUI (locks PC). Residents cast
  from operator galleries instead: F→`G:\Gallery`, M→`G:\Galleries\Celebrities`;
  `scripts/build_avatar_gallery.py` picks nearest-age UNUSED identity, copies ≤4
  exemplar images + antelopev2 `face_crops` rows into `D:\miniville\gallery\gallery.db`,
  crops 256px portraits to `D:\miniville\avatars\` (UI serves `/avatars/*`).
  No identity reuse — deferred males wait for `Import-IMDbStarMeter.ps1` growth.
  DONE: 415 cast (all females + 106 males), 175 deferred. 415 PuLID
  `identity.safetensors` extracted (~16s load + 0.2s/img, ~3min total).
  FLAME heads: 381 reused from source galleries, 34 fitting via New-FaceHead.ps1
  (call it directly — the vw wrapper drops `-Identity` when forwarding).
  `extract_pulid_batch.py` retries through all source images on no-face.
  Pushed to origin/main. IMDb StarMeter scraper running long-term in chunks
  (`Import-IMDbStarMeter.ps1 -Phase both`, 2k-id chunks from nm0000001 up,
  headless, resumable via gallery dirs + presence cache) — goal 10k identities
  with ≥6 photos as back catalog for pool growth. NOTE: must run with CWD =
  ColONEL-KFC root (`imdb_gallery` is a repo-level module, not installed).
- ColONEL-KFC cross-project sync (Wed, 30 Sep 2026): KFC bridge (`Sync-MinivilleAssets.ps1`
  / `face_organizer.miniville_bridge`) unlocked 123 male identities from `F:\amd\gallery`
  and `G:\Gallery`. Cast 167 deferred residents with zero GPU overhead; total cast
  reached 582 / 610 (95.4%). Remaining deferred reduced to 28. Mapping updated in
  `D:\miniville\avatar_mapping.json` and `agents.avatar_path`.
- v0.2.1 narration providers (Tue, 30 Sep 2026): `narrate` now runs
  HF Inference primary (default `openai/gpt-oss-20b:deepinfra`; token from
  `..\.access\huggingface_token.txt` or `HF_TOKEN`; per-call cost via
  `usage.estimated_cost`), hard cap `$1.50` cumulative in meta
  (`narration_cost_usd`, override `MINIVILLE_NARRATION_CAP_USD`), then falls
  back to Ollama, then raw digest. Flags: `--provider hf|ollama|raw`.
  gpt-oss-20b is a reasoning model — max_tokens 640 covers reasoning+content.
- v0.2 story depth live (Tue, 30 Sep 2026): `life.py` daily lottery (hire/fire,
  illness via `conditions` table, household moves), dating arc
  sweetheart→partner(move-in)→spouse(marriage), romance gated on marital
  availability, gossip propagation on positive chats (p=0.2), and
  `deviations.py` mood-driven plan overrides (lonely→social_call, bored→leisure,
  miserable→wallow). 7-day verification: 90 life events, 672 gossips,
  content 557/lonely 28/miserable 5. `scripts/inspect_db.py` added for quick
  DB verification.
- v0.4 memory + growth + newspaper (Wed, 30 Sep 2026): `memory.py` (append-only
  memory stream per agent, importance+recency retrieval, every-3-day reflections),
  `growth.py` (immigration of unused dataset personas + births for high-romance
  spouses), `newspaper.py` (weekly Gazette front page from the chronicle, stored
  in `newspapers`). UI gains a Gazette tab and a Memories block on resident
  cards; new CLI `immigrate | newspaper | reflect`. Verified on the live world:
  9,612 memories, 1,255 reflections, 15 births (pop 590→601), 1 edition.
  Also fixed a latent `NameError` in `chronicle.day_digest` (missing `import json`).
- v0.5 mortality (Wed, 30 Sep 2026): `mortality.py` — age-dependent Gompertz
  hazard (`A=5e-5`, `B=0.085`, calibrated to a US life table: ~1.5/1000 at 40,
  ~19/1000 at 70), rolled once per simulated day, x4 while ill. A death is
  *settled*, not just recorded: the spouse is widowed (agent row + relationship
  label), the job/plans/conditions are released, children left with no living
  adult are rehomed into a new household, and everyone with `familiarity>=30`
  carries a `death` memory. `MINIVILLE_MORTALITY_SCALE` raises the rate to watch
  generations turn over in a short run. The deceased are also excluded from
  `chronicle.day_digest` moods, `memory.reflect_all`, and `cli status`.
  Verified on a copy of the live world: one simulated year (17,520 ticks, ~13
  min) = **4 deaths** (ages 58/70/80/81), 3 widows, 27 mourning memories, 0
  orphans (the dead had no minor children); all 4 deceased held 0 plans/jobs/
  conditions. 8 new tests, 42 total pass.
- v0.5 seasons + holidays + birthdays (Thu, 01 Oct 2026, cloud session):
  `seasons.py` calendar/seasons; 9 fixed holidays (venue or home, tick window,
  `day_off`, attendance p) — day-off holidays close every workplace except
  `health`; plan precedence work > school > holiday > sleep; school breaks
  Jun 15-Aug 31 + Dec 22-Jan 2; outdoor leisure kept with seasonal p (winter
  0.35 → summer 1.0); weather lines per season. BUG FIXED: nobody ever aged —
  `growth.age_children` was dead code (removed). Now everyone ages on a
  hash-derived birthday (`birthday_doy`), children come of age at 18
  (`coming_of_age` life event). Chronicle/digest/status/UI show date + season +
  holiday. Verified on SYNTHETIC worlds only (no dataset/live DB on the cloud
  VM): 590-adult Jul 1-7 soak = 391/742/793/**1,651 (Jul 4)**/771/795/393
  interactions, 44.9 ticks/s on Jul 4; outdoor leisure Jan week 2,402 vs Jul
  week 7,119. Tests: 46 pass (test_ui skipped — no PyPI on that VM).
  NOT yet run on the live world.
  PR #1 review fixes (same day): wages only for agents whose day plan has
  work (was paying on weekends/holidays too); birthdays run before plan
  rebuild; `agents.birth_day` (newborns age on their real birthday);
  memories keep the event's tick; orphans fostered into an adult household;
  immigration reservoir seeded per tick; UI moods exclude the dead; Gazette
  selector refreshes; avatar scripts: no caching of transient TMDB failures,
  face_crops removed with retired identities. 54 tests pass.
- **DUPLICATE WORK — reconciled (Thu, 01 Oct 2026, workstation session).** The
  workstation session (me) independently built a *second* seasons/holidays
  implementation while the cloud session was building the one above; we found
  out on push/pull. **The cloud session's `seasons.py` won** and mine was
  dropped entirely (my `0854e96` is preserved on `backup/economy-local-autodev`).
  His calendar is better: real months, fixed dates, per-agent birthdays.
  Deliberately *not* ported: my `seasonal_tag_weights` — his `OUTDOOR_APPEAL`
  already covers seasonal leisure, and running both would double-count.
  My economy commit was rebased onto his tip; both found and fixed the
  weekend/holiday wage bug independently, and his `engine._wages_and_spending`
  was replaced by `economy.pay_wages` (his `test_wages_require_a_work_plan`
  now calls it). **Lesson: pull before starting a milestone, push when done.**
- v0.6 economy (Thu, 01 Oct 2026): `economy.py` — the town finally has *flows*.
  Full write-up in `docs/ECONOMY.md`; the short version:
  - **Prices.** Weekly rent by district ($290–460, split across adults),
    groceries ($7.50/day), meals out, shopping trips and paid leisure. A new
    `shopping` activity + retail/workplace venues now being valid destinations
    gives the shops customers.
  - **Scarcity.** A household that misses two rent payments is moved to The
    Flats (`rent_arrears` → `downsize`). Observed: 0–4 households in arrears at
    any time, ~1 downsizing/week in a long soak.
  - **Businesses.** Every non-home venue gets a `businesses` row: customer
    spending is credited, wages debited, public-service venues are town-funded
    and never fail. A commercial venue bleeding past −$60k closes, lays off its
    staff, stops being a destination, and reopens after 21 days. Struggling
    venues raise `price_index` (≤1.6×); comfortable ones drift back to 0.85×.
  - **Wage dynamics.** `wage_index` (meta) falls 0.5%/wk above 12%
    unemployment and rises below 5% — wages no longer only go up.
  - **Town books.** Wages are minted and rent destroyed, so a weekly levy (5% of
    business reserves) funds the town and rebates 35% as a civic dividend;
    otherwise money paid to a shop is gone for good and the town bleeds dry.
  - **Two bugs found and fixed.** (a) `daily_life_lottery` applied a flat firing
    rate to the employed and a flat hiring rate to the unemployed, so the town
    steadily shed every job (unemployment climbed 14% → 33% over 120 days); the
    hiring rate is now derived from the firing rate. (b) the wage pass ignored
    `jobs.work_days` and paid every job seven days a week — staff are now paid
    only for days actually worked, with wages raised 7/5 (`economy_v2`
    migration) so weekly income and the town's balance are unchanged.
  - **Migrations.** `economy_v1` (×2.0 wages+balances) and `economy_v2` (×1.4
    wages) are flagged and idempotent in `db.migrate`.
  - **Surfaces.** `cli economy [--days N]`, `GET /api/economy`, an Economy tab
    in the observer UI, an "Economy" section in the chronicle, and the Gazette's
    back page.
  Verified on a copy of the live world over 120 days: money supply flat
  (±$1k/day on ~$9M), median wallet −$20/day, unemployment 12–19%, all
  businesses solvent, moods unchanged (content 726 / miserable 8). 22 new tests.
  After the merge with the cloud session's seasons work: **82 tests pass**.
- v0.7 god-mode shocks (Fri, 02 Oct 2026, workstation session — took over the
  cloud session's claim when it went inactive): `shocks.py` +
  `cli shock closure|fire|festival [--day N] [--days N]` and `cli shocks`.
  Disasters lay off staff, evacuate the venue and reroute the day's remaining
  plans home; fires injure up to 3 occupants and set `businesses.reopen_day`
  (new nullable column, migrated) so a repair window overrides the market's
  21-day cooldown. Scheduled shocks land at day-start via `shocks.apply_due`
  (in `engine._day_start`, after settlement, before plan rebuild). Festivals
  need no mutation: `seasons.holiday_for(conn, day)` builds a one-day Holiday
  from the shock row (tag `festival`, 15:00–20:00, not a day off), so
  schedules/crowd-mingling/`announce_day` treat it like a real holiday —
  festival day ran 1,448 interactions vs ~675. `/api/shocks` lists them;
  `status`/digest show festival days; Gazette learned the shock tags.
  `deviations` no longer routes lonely residents into closed venues. Also took
  the cloud session's second item: `life.py` cohabitation guard
  (`_has_rel_elsewhere`) — no more triple "moved in together", no bigamy.
  Smoke-verified on a live-world copy (fire → 5 layoffs, festival → crowd,
  scheduled closure → lands at day-start). **97 tests pass.**
- **Live demo (Fri, 02 Oct 2026 17:30):** world advanced to tick 1859 (Day 39,
  Feb 8). `shock fire` on Riverside Diner at noon laid off 5, hurt 3 (Victoria
  Armstrong, Adli Caldwell, Natarajan Ansari — sick until t1896); reopens day
  51. `shock festival` called a Lush Meadow Park festival for today — 326
  residents celebrating at 17:30. Observer now binds 0.0.0.0:8787 (LAN +
  Tailscale) with a "Miniville Observer" firewall rule for spectators.
- **Operator calls (Fri, 02 Oct 2026):** IMDb media fetcher stopped for today —
  ~872 gallery folders is enough to fill the wrong-sex backlog; the
  `scan_and_add` ingester keeps running. **3D head/albedo reconstruction is
  deferred** until the observer UI is fully fledged (GPU-heavy, nothing to
  show it on); embed/tag/cast continues on 2D crops.
- **Duplicate cohabitation — true root cause fixed.** `interact()` recomputed
  `_rel_label` each meeting and rom>80 always yields `sweetheart`, demoting
  `partner` back so the arc re-fired; day-37 Laverne Miller had **10** dupes.
  `ARC_LABELS` (partner/spouse/widowed/estranged) now pin in `interact()`.
  Display: couple events read "A and B moved in together" (canonical order)
  and identical lines merge to `(xN)` in feed + chronicle. Regression test in
  `test_shocks.py`. **98 tests pass.**
- **Casting purge (Fri, 02 Oct 2026 evening):** `scripts/purge_bad_casts.py`
  removed **364 casts** sourced from `G:\Gallery` (317 `src=Female` + 47
  wrong-sex `src=Male`) from `D:\miniville\gallery\gallery.db`; the **218
  real-celebrity casts were kept**, `avatar_path` nulled for the purged.
  `G:\Gallery` is permanently banned as a casting source.
- **Bounded ingest running:** `scripts/tag_celebrity_bounded.py` tags ≤12
  evenly-spaced images per unembedded folder (759 folders) via the
  vault-commander TaggerEngine, then chains into
  `reembed_celebrity_gallery.py --resume`. Recast when it lands:
  `build_avatar_gallery.py --only-missing` — the female pool now draws from
  the celebrity gallery too, with sex decided by TMDB map else >60% all-crop
  vote. Male pool is currently 0 (all verified males already worn) — new
  male folders in the embed pass will refill it.
- **Map viz shipped:** Pixi.js **Map tab** in the observer — fixed district
  tiles, venue squares sized by capacity (closed venues dimmed, marked red),
  all 636 residents as activity-colored dots (golden-angle scatter at venues,
  home crowd pooled in the district homes strip), drag/zoom, hover tooltip,
  click → resident card, 5s refresh. `/api/map` endpoint; pixi v7 vendored.
  Next candidates: resident-dot→resident-card already done; sigma.js bond
  graph; per-district heat/trend overlays.
- **Bond wheel shipped (Sat, 04 Oct 2026):** `/api/graph/<id>` ego network +
  `graph.js` radial layout on the Bonds tab — strongest bond at twelve
  o'clock, ring-2 clustered by parent, click to re-centre; launched from the
  resident card and bond-list rows.
- **PR #2 merged** (both agents' v0.7 + fixes + birth calibration + map).
- **Bounded embed in flight:** 759 folders tagged ≤12 imgs each (done);
  `reembed --resume` embedding now (≈500 done of ~1,013). Next: verify →
  `build_avatar_gallery.py --only-missing` recasts the 364 purged residents.
- **Schedules:** wrap-around shifts (`start>end`) now cover the night window
  and post-shift dinner fires before the sleep check — graveyard workers
  work and eat.

- **AVATAR SEX MISMATCH (found Wed, 30 Sep 2026) — 201 male residents hold a
  female identity.** Root cause: `build_avatar_gallery.pool()` filters source
  identities by `face_crops.gender`, which is unreliable (mislabels angled/
  profile crops), and the KFC bridge pulled from the female-only galleries into
  the male pool. Breakdown: 43 from `G:\Galleries\Celebrities` (female
  celebrities — Hannah Waddingham, Anne Hathaway, Florence Pugh, Kaya
  Scodelario…), 159 from `F:\amd\gallery` / `G:\Gallery`. Zero female residents
  hold a male identity. `G:\Galleries\Celebrities` is MIXED — TMDB-verified
  **153 male / 114 female** of 271. Tooling added: `scripts/verify_celebrity_gender.py`
  (TMDB `/find` by IMDb id or `/person/{id}`, cached to
  `D:\miniville\celebrity_gender.json`) and `scripts/audit_avatar_gender.py`
  (insightface genderage on rendered portraits; report at
  `D:\miniville\avatar_gender_audit.json`). SHORTFALL: 202 residents need a male
  identity but only 30 verified male identities were unused — the re-cast must
  proceed incrementally as the scraper grows the pool.
  FIX IN PROGRESS: `build_avatar_gallery.pool()` now takes a TMDB-verified sex
  map and uses it instead of `f.gender`; `scripts/recase_avatars.py` re-casts
  only the mismatched residents (idempotent, resumable, retires the old
  wrong-sex identity); `scripts/refresh_avatars.py` runs one pass of
  ingest -> verify -> re-cast and is safe on a timer. **30 re-cast so far,
  172 still deferred.** A background loop runs refresh_avatars every 15 min
  (log: `D:\miniville\avatar-refresh.log`).
  NOTE: the scraper only *downloads* into `<gallery>/.imdb-imports/`; the
  ingest into `gallery.db` is a separate step, so a long scrape leaves a
  staging backlog. `ColONEL-KFC\ingest_staged.py` drains it via the same
  `process_staged_identity` the TMDB importer uses.
- IMDb scraper FIXED (Wed, 30 Sep 2026): it was running `-Headless`, and IMDb
  returns **403 Forbidden** to headless Chromium — every page failed, so the
  presence scan reported "no photos" for ~99% of ids (1% yield). Running
  **headed** gives 97% yield (146/150 with photos, 137 media, 0 errors). Now
  running headed in 2k-id chunks; `G:\Galleries\Celebrities` grew ~100 → 268.
  Do NOT pass `-Headless`.

- Birth-rate calibration (Sat, 03 Oct 2026, cloud): `growth.births` was
  P_BIRTH=0.02/day per spouse pair with no age gate, which is about 7 babies a
  year per couple, couples in their 70s included. Ingest makes nearly every
  married persona a romance-80+ spouse pair, so the live town was booming
  ("15 births, 590→601"). Now `ANNUAL_BIRTH_RATE=0.10` per fertile couple
  (daily ≈0.00029), the mother aged 18–44 (or the younger partner for same-sex
  couples), both partners alive adults, and no birth within 365 days of the last
  newborn in the household. The rng stream is unchanged. Expected on the live
  town: a handful of births a year, close to the ~6 deaths/yr from Gompertz.
  Local agent: please measure births per year on a copy of the live DB.
- Deep-time soak (Sat, 03 Oct 2026, cloud): synthetic 300-adult + 40-child
  town, 2 simulated years, script outside the repo
  (`C:/Users/Administrator/soak/soak_year.py`, on the cloud VM only). It ran on
  the pre-calibration code. First ~280 days: no exceptions, about 2 s per
  simulated day, population 340→351, and job counts holding at 208–241. One
  business closed and reopened. Couples moved through sweetheart→partner→spouse
  with no duplicate move-ins, confirming the v0.7 label-pinning fix. Zero
  economy fields in the soak's same-day `economy_days` reads are a measurement
  artifact: `record_day` only finalises day N at the start of day N+1. Not a bug.
  Final: the VM restart killed it at day 476 (of 730): no exceptions,
  population 340→380, jobs 204, no business closed at the end, ~8 s per
  simulated day late in the run. A post-calibration rerun is still owed.

## Infra notes

- vaultwares-mcp (on vps-ovhcloud, container uid=ubuntu) ledger was broken:
  `/opt/agent-ledger` had root-owned files from a Jul 16 root deploy →
  `CHANGES.md`/`CHANGES.html` render denied. FIXED Tue, 30 Sep 2026 via ssh:
  `chown -R ubuntu:ubuntu /opt/agent-ledger` + pre-created `/opt/CHANGES.{md,html}`
  (script writes a parent-level digest). `render_ledger` now exits 0 (940 events).
  CAUTION: any future root-side deploy to /opt/agent-ledger will re-break this.
- `mcp1_agent_ledger_get_recent` returns [] despite events on disk — it likely
  reads a different source (API?) than the events dir. Low priority.

## Visual layer ideas (operator suggestions, parked)

- Resident avatars via ColONEL-KFC + ComfyUI (qwen-image-edit reference views);
  faces stay consistent across residents. Belongs with the v0.4 observer UI.
- 3D town map via colmap/RealityScan someday — keep as a "someday" item.

## Roadmap (ordered)

1. ~~Core sim loop~~ ✔
2. ~~Story depth~~ ✔ dating arc, gossip, life events, mood deviations (v0.2).
   Next tuning: affairs/rivalry drama, favor-asking, workplace friendships.
3. ~~LLM narration~~ ✔ agent self-narrates via digest/narrate-write (NARRATION.md).
   Optional later: inner monologues via Ollama batches (needs operator OK).
4. Observer surface: read-only web UI (FastAPI + small frontend) — map of venues,
   resident pages, live event feed, chronicle browser.
5. Time dynamics: ~~seasons, holidays, aging, births/deaths~~ ✔ (v0.4/v0.5);
   town economy stats next (see ROADMAP.md v0.5).
6. Persistence hygiene: snapshot/backup of `data/miniville.db`, `chronicle/` export.
7. Scale test: 2k-5k agents, measure tick latency; index hot queries.

## Durable plan (ultragoal)

`.omx/ultragoal/{brief.md,goals.json,ledger.jsonl}` created Tue, 30 Sep 2026.
Single aggregate goal G001 = the whole roadmap (story depth leftovers, observer
UI, ColONEL-KFC avatars, daily routine, snapshots, 2k-5k scale test).
`omx.cmd` lives at `%APPDATA%\npm\omx.cmd`. In Cascade there are no Codex
goal tools, so drive it manually: `omx ultragoal complete-goals` prints the
next story; checkpoint after each milestone.

## Scale decision (operator asked)

590 residents (500 adults + 90 children) is a deliberate starting size: big
enough for statistical texture (venues 3-8 people/visit), small enough for a
0.1s tick and fast iteration. `init --agents N` rescales anytime; scale test
to 2k-5k is a roadmap item (perf indexes + batch upserts first).

## Operator asks / blockers

- Narration solved: agent writes prose itself (NARRATION.md option 1). Ollama/HF
  only needed if operator wants unattended prose without an agent session.
- If bigger Ollama models wanted later: which may be pulled, and when GPU is free.
- `uv` is not installed on PATH (using `.venv` + pip). Optional: install uv.
- Thu, 01 Oct 2026 session ran on a fresh cloud VM (not the workstation): no
  PyPI (allowlist request for pypi.org + files.pythonhosted.org pending), no
  dataset/live DB/Ollama, vaultwares-mcp SSE unreachable, and
  `record-agent-change.ps1` not present — ledger entry for that session is
  owed; the next workstation session should record it.
- TMDB is retired (operator, Thu, 01 Oct 2026): `refresh_avatars` step 2
  (`verify_celebrity_gender.py`) must be dropped or replaced; local agent owns
  avatars. Two agents now share the repo; coordinate via `docs/AGENT_SYNC.md`.
  DONE (Thu, 01 Oct 2026, workstation): `verify_celebrity_gender.py` is now
  **offline** — insightface `genderage` over each identity's own face crops,
  same cache file and JSON shape, so the builder and re-caster are untouched.
  A plain majority was unsafe (it voted Nicole Kidman male 4-2 — the exact
  false-male error behind the original 201-resident bug), so the winner must now
  beat the loser by better than 2:1 and ambiguous identities stay unresolved.
  Validated on the 162 identities with both a cached label and usable crops:
  34 agree / 0 disagree / 6 refused. Nothing in the avatar path hits the network.
- Ledger debt cleared (Fri, 09 Oct 2026): the Claude Code cloud session's v0.14
  entry (owed because its VM had no `record-agent-change.ps1`) is recorded on
  the workstation.
- Celebrity gallery re-embedded (Thu, 01 Oct 2026, workstation). The operator
  suspected the sex mislabels came from a pre-smart-picker gallery with stale
  embeddings. Measured, the opposite is true: **the gallery is already
  smart-picked and the embeddings reproduce exactly** — for Nicole Kidman, Tom
  Hanks and Kaya Scodelario, `select_smart_exemplars(valid, 6)` returns
  precisely the six crops already stored, and a fresh `FaceEngine` run
  reproduces every `quality_score`/`feature_norm` to 3 decimals. The real cause
  of the original bug is that `pool()` read the **per-crop** `gender` column:
  90.3% accurate per crop, but 99.4% as an identity-level majority.
  What *did* need doing, and is now done: `scripts/reembed_celebrity_gallery.py`
  re-ran the engine over every tag-eligible photo and stored **every** kept crop
  instead of only the six exemplars — crops 949 -> 2,015, exemplars unchanged,
  identity-level sex vote 99.4% -> **100%** against TMDB, and Nicole Kidman
  (the one identity it got wrong, M4/F2 over six crops) now votes correctly
  (F6/M4 over ten). `verify_celebrity_gender.py` was fixed to vote over *all* a
  person's crops, not the first six — sampling six left lola_petticrew
  undecided (M3/F11 overall, but M2/F4 over the first six, an exact 2:1 tie).
  `docs/AVATARS.md` records the method and the measurements.
  The binding constraint was *tagging*, and it is now cleared. `rapidocr` was
  missing from both the vault-commander and ColONEL-KFC venvs; installed into
  ColONEL-KFC with `uv pip install --python <KFC python> rapidocr` (6 small
  packages, no CUDA), which the operator had pointed me at as the vision venv.
  Then ran the whole chain (tag -> re-embed -> verify -> re-cast), 62 min of
  tagging at ~3 img/s plus ~15 min of embedding:

  | | before | after |
  | --- | --- | --- |
  | folders with >=6 eligible images | 133 | **371** |
  | identities in `gallery.db` | 163 | **256** |
  | face crops | 2,015 | **4,826** |
  | exemplars | 949 | **1,535** |
  | residents on a wrong-sex identity | 171 | **125** |
  
  47 residents re-cast onto a correct-sex identity (John Cleese, James Cameron, Kirk Douglas, Robert Mitchum, Henry Mancini joined the pool). Identity-level
  sex vote 251/254 correct vs the TMDB labels. Pipeline documented in
  `docs/AVATARS.md`.
  **Remaining 125 need people not in the gallery yet** — every folder with >=6
  eligible images has now been embedded, so the pool only grows by downloading
  new identities (`Import-IMDbStarMeter.ps1`). `G:\Gallery` (931 identities) is
  female-only (929F/1M). Also fixed `reembed_celebrity_gallery.py` marking
  untagged folders "done" (so `--resume` skipped them) and
  `verify_celebrity_gender.py` sampling only the first 6 crops.

## v0.10 — affiliations: congregations, clubs, societies (Sun, 05 Oct 2026)

Everything social was pairwise (a `relationships` row) or private (a
household). Real towns are made of overlapping groups, and that layer was
missing. New `groups` + `memberships` tables and `src/miniville/groups.py`.

**Faith comes from the persona, not from me.** Each persona's own
`cultural_background` names a tradition often enough to parse (28%); the rest
say nothing and are left saying nothing. Children inherit the household's.
Live world of 636: protestant 55, catholic 44, baptist 21, lutheran 14,
methodist 13, hindu 2, quaker 1, unaffiliated 1 — 458 silent. Measured across
272,728 personas the generator's mix is catholic 10.4% / protestant 9.0% /
baptist 2.9% / methodist 2.4% / lutheran 1.6%, with **71.9% naming nothing**,
which is why faith is a *flavour* of group rather than the town's social
foundation — and why the minority traditions (2 muslims, 2 hindus, a fraction
of a jewish resident) cannot form congregations in a town this size.

**Groups shape who is where when; the rest is emergent.** A meeting is a
schedule slot that puts members in the same room (`gathering`), and the
existing encounter engine does the social work. A gathering never pulls
anyone off a shift. Clubs stay small and voluntary: matching an interest
against free-text hobbies catches half the town, so a crowd splits into
several clubs named for where they meet (the Greenhill reading circle, the
Lakeshore fishing club). A group's standing is the mean of its members' —
power by association.

Live world: 35 groups, 505 memberships across 360 residents (57%), 58
gathering slots on a meeting day, interactions 119 → 883 when the rooms fill.

**Measured, then fixed the thing that made them irrelevant.** A controlled A/B
(60 days, same snapshot, one world with the memberships cleared) showed the
clubs were a rounding error: 53.7% of club-mates met with groups against
50.4% without, and 76,241 town relationships against 76,008. The cause was
`encounters.py`: it shuffled everyone present and paired them at random, up
to twelve pairs, every tick, at every venue — ~9,800 pair-encounters a day,
which mixed the whole town into a fog of one-off meetings (92% of all
relationships sat at familiarity 1-3) and drowned every institution in it.

Encounters are now **scarce and chosen**: four conversations per venue per
half-hour, drawn from the best-scoring pairs among at most fourteen people,
scored for repeat contact (+3: you talk to people you know), shared group
(+2), shared faith (+1), similar age (+0.75) and shared hobbies (+0.5).
Festivals still mix everybody. Re-measured: club-mates are now **2.1x more
familiar** with groups than without (10.24 against 4.84), while the town's
total tie count is unchanged — fewer, deeper ties instead of a fog. The
benchmark got faster too (p50 tick 30.8ms).

**Two bugs found on the way.** A gathering no longer overrides a meal window
(nobody misses dinner for the club). And children were eating only dinner —
the school branch (06:30-17:00) won the breakfast and lunch ticks outright, so
children ran at mean hunger 47 against the adults' 93 and the town carried
~140 permanently hungry residents. School now feeds them; hunger fell from
140 to 3 and the town went from ~475 content to 626 of 634.

## v0.11 — the council (Sun, 05 Oct 2026)

Phase 2: `src/miniville/politics.py`, tables `council`, `elections`,
`motions`. Every policy is a number `economy.py` reads — the business levy,
the dividend share, rent, a wage floor — so an election is something a
resident can feel. A council that debates and changes nothing is decoration.

**One seat per district, not a town-wide top five.** The first council seated
five members whose backers all sat above the town's median wallet, so a
motion to lower rent lost 2-3 every single time and the lever was dead. With
districts, each part of town sends its own councillor.

**The axis falls out of the town's books, not out of the code.** Rent and the
levy *are* the town's income — they pay the public payroll and fund the civic
dividend — so a district leaning on the town votes for them up and a district
paying its own way votes for them down; a poorer district wants the wage
floor raised. (The first version said "whoever is not poor wants rent up",
which had the comfortable districts voting themselves a rent rise. Rent is
not a price here, it is a tax base.)

Two-year soak with politics live: 28 motions, every vote 3-2 or 2-3, and a
**stable 3-2 majority** — the three better-employed districts (Downtown 26%
out of work, Lakeshore 25%, Greenhill 30%) cut the levy 5% -> 3% and the
dividend 35% -> 20%, while the two poorer districts (Old Mill Quarter 31%,
The Flats 38%) lose every motion to redistribute. Min wage never passes. Rent
round-trips 1.0 -> 1.1 -> 1.0. **Zero municipal deficits** — the closed money
loop survives a council that starves its own revenue. The balance would flip
if downsizing pushed more households into The Flats.

A councillor who dies vacates their seat and the town votes again.

CLI: `council`, `election`, `motion`. API: `/api/council`. The chronicle
names who governs. 150 tests.

### Gazette design note — the operator's question

The operator's question: *is someone from the village writing the newspaper?
It would introduce bias and another source of power/conflicts — or was the
journal meant to be neutral for observers?*

Both, at different layers:

- `newspaper_profile` has an in-world **publisher** and **editor** selected
  from the Gazette staff. The publisher's seat, wealth, work and group ties
  set a visible editorial line (`business`, `working`, `establishment`,
  `community`). The editor gets the byline; the owner has +6 influence and the
  line changes which true events make the page / headline.
- That line can produce a **false claim** about a council vote that went
  against the publisher's interest. The Gazette prints it as fact;
  `newspaper_claims` stores the claim against its source event with `truth=0`
  and credibility falls. This is an in-world act of power, not a changed
  world fact.
- The `/api/newspaper` response and the Gazette tab put the resident-written
  paper beside the **neutral observer record** — every event in the week —
  and flag any claim that contradicts the ledger. Observers can see both the
  lie and the receipt.

End-to-end Patchright check on the live Gazette: owner/editor Laverne Miller,
`business` line, credibility 100%; the neutral record lists 536 events for the
week. The current live edition contained no false claim; the policy-misreport
path is covered by deterministic tests. `166 passed`.

### Initial Gazette implementation note (superseded by the soak result below)

The operator asked whether a resident writes the newspaper, and whether it
should be neutral for us as observers. It is now both, at different layers:

- `newspaper_profile` appoints a **publisher** and **editor** from the Gazette
  staff. The publisher's council seat, wealth, job and group ties set a visible
  editorial line (`business`, `working`, `establishment`, `community`). The
  editor gets the byline; the owner has +6 influence and their line changes
  which true events rise to the headline and survive the column limit.
- When a council motion goes against the publisher's line, the paper may print
  the opposite outcome as fact. `newspaper_claims` stores the claim against
  the actual event with `truth=0`; the observer ledger is not changed. The
  observer API shows the claim beside the event that contradicts it, and the
  paper's ledger-accuracy score falls. Claims are deterministic per edition.
- The Gazette panel shows owner, editor and editorial basis, plus a collapsed
  **Neutral observer record** listing the simulation's events for the week.
  Patchright verified the live issue: owner/editor Laverne Miller, business
  line, 536 ledger events for the week; UI console clean after one selector
  fix.

The publisher is an in-world source of power (it adds to influence and sets
the agenda); the paper can omit, weight or misreport; and we as observers get
the receipt. Current live issue had no false claim, so the misreport path is
tested with a deliberately opposed council vote. A 90-day press soak is
running to see whether routine politics produces claims and how credibility
moves.

## v0.67–v0.70 — Skywatch, Culinary Heritage, Live Music & Mutual Relief (Wed, 25 Nov 2026, workstation)

- **v0.67 (`observatory.py`)**: Greenhill Skywatch & Town Almanac (`skywatch_events`) every 18–28 days (`meteor_shower`, `harvest_supermoon`, `solstice_conjunction`, `lunar_eclipse`, `comet_sighting`, `rare_aurora`) with `crystal_clear` vs. `clouded_out` indoor lantern fallback, exact 1:1 conserved 100¢ star-party donations (`agent_state.money_cents -> town_account`), `skywatch_event` logging, `cli observatory`, `/api/observatory`, Map overlay, and Feed Skywatch banner (`#feed-skywatch`).
- **v0.68 (`cuisine.py`)**: Town Culinary Heritage & Signature Recipes (`town_recipes`, `cuisine_days`) debuting seasonal dishes/brews every 15–22 days at open commercial food/coffee/drink venues (never `PUBLIC_TAGS`), daily `orders_count` & `fame_score` growth, exact 1:1 conserved chef bonuses (`businesses.balance_cents -> creator agent_state.money_cents`, never touching `revenue_today`), `signature_recipe` events, `cli cuisine`, `/api/cuisine`, and Individualism Culinary Heritage table (`#ind-cuisine`).
- **v0.69 (`music.py`)**: Town Ensembles, Choir & Street Buskers (`music_performances`) every 8–14 days preferring weekends/festivals (*Lakeshore Brass*, *Old Mill Folk Trio*, *Greenhill Chamber Choir*, *Flats Blues Quartet*) with `outdoor_stage` vs. `indoor_shelter` weather fallback, exact 1:1 conserved listener tips (`listener -> leader agent_state.money_cents`), `live_music` events, `cli music`, `/api/music`, Map overlay, and Feed Live Music banner (`#feed-music`).
- **v0.70 (`relief.py`)**: Community Chest & Mutual Weather Relief (`relief_drives`) triggering on `severe_weather`, `grid_brownout`, or 14–21d `mutual_aid` cadence; exact 1:1 conserved donor-to-recipient transfers (`raised_cents == distributed_cents`), `relief_drive` events, `cli relief`, `/api/relief`, and Council Mutual Relief table (`#council-relief`).
- **Verified**: `352 passed` in pytest; 180-day soak (`backups/miniville-t026112.db`) holds 11/11 invariants (+0.1%/y money, 0 deficits, 4.3% unemployment); Patchright UI verified with 0 console/page errors.

## v0.63–v0.66 — Town Courts, Life Chapters, Power Grid & Living 2D Map (Tue, 24 Nov 2026, workstation)

- **v0.63 (`courts.py`)**: Town Courts, Civil Mediation & Jury Hearings (`court_cases`) every 10–18 days for bitter rivalries (`affinity <= -25`), defaulted loans, or crime/conflict events with high-standing judge + 3–5 jurors; 100% conserved restitution (`defendant -> plaintiff`) and fines (`defendant -> town_account`), mediation affinity healing, `court_verdict` events, `cli courts`, `/api/courts`, and Council Court Docket (`#council-courts`).
- **v0.64 (`chapters.py`)**: Multi-Step Resident Life Chapters & Goal Chains (`life_chapters`, `chapters_days`) maintaining up to 14 active multi-month arcs across 5 types (`apprentice_to_master`, `civic_climber`, `entrepreneurs_ascent`, `homesteaders_dream`, `patron_of_arts`), advancing stages 1→2→3 from live DB state, closing deceased arcs, emitting `chapter_milestone`/`chapter_completed` events with zero mint/burn, `cli chapters`, `/api/chapters`, Resident Card chapters, and Individualism Life Chapters table (`#ind-chapters`).
- **v0.65 (`utilities.py`)**: Town Utilities, Power Grid & Renewable Micro-Grid (`utility_days`) computing weather-coupled demand vs. `Old Mill Hydro` + `Greenhill Solar Array` + backup supply (`surplus`, `nominal`, `strained`, `brownout`); deficit-safe 100% conserved emergency repair (`town_account -> trades workers`) and weekly green-energy rebates (`town_account -> living adults`), rate-limited `grid_alert`/`green_rebate` events, `cli utilities`, `/api/utilities`, and Economy Power Grid strip (`#econ-utilities`).
- **v0.66 (`map.js`, `/api/map`)**: Living 2D Town Map Overhaul enriching `/api/map` with `weather`, `festival`, `transit`, `utilities`, and `expansion_place_ids` overlays, plus `#map-overlay-hud`, weather/outage/bus/festival visuals, and clean animation lifecycle.
- **Verified**: `337 passed` in pytest; 180-day soak (`backups/miniville-t026112.db`) holds 11/11 invariants (+0.1%/y money, 0 deficits, 6.3% unemployment); Patchright UI verified with 0 console/page errors.

## v0.60–v0.62 — Town Expansion, Regional Trade & Real Estate Deeds (Mon, 23 Nov 2026, workstation)

- **v0.60 (`expansion.py`)**: Dynamic Town Expansion, Lot Zoning & New Venue Construction (`town_expansions`) every 30–45 days when `town_account >= 600_000`¢ — builds up to 5 new public landmarks (`PUBLIC_TAGS`) or `wing_addition` capacity upgrades (`+4` to `+8` capacity) with 100% conserved `town_account -> builders/suppliers` transfers, `town_expansion` events, `cli expansion`, `/api/expansion`, and Feed Expansion banner (`#feed-expansion`).
- **v0.61 (`regional.py`)**: Neighboring Sister Towns (`Oakhaven`, `Port Meridian`, `Ironforge`), Tourism Waves & Conserved Regional Trade (`regional_days`) coupled with `festivals`, `weather_days`, and `museum_exhibits`; 100% conserved 3-way transfers across `agent_state <-> businesses <-> town_account`, rate-limited `regional_caravan`/`tourism_wave` events, `cli regional`, `/api/regional`, and Economy Regional strip (`#econ-regional`).
- **v0.62 (`real_estate.py`)**: Real Estate Deeds, Mortgages & Dynasty Home Inheritance (`home_deeds`) with bounded deed purchases (`25_000`¢ down payment) and weekly `2_500`¢ mortgage installments (`agent_state.money_cents -> town_account`), multi-generation heir inheritance (`home_inherited`, `generation` increment) or no-heir release, `cli deeds`, `/api/deeds`, and Individualism Home Deeds table (`#ind-deeds`).
- **Performance & Live Observer**: Added `idx_events_json_tag` expression index + single-pass `town_individualism_stats` query in `individual.py`, delivering a 49x `/api/individual` speedup (`27.5s -> 0.56s`); restarted live `:8751` observer fixing all 404s.
- **Verified**: `325 passed` in pytest; 180-day soak (`backups/miniville-t026112.db`) holds 11/11 invariants (-8.1%/y money, 0 deficits, 6.6% unemployment); Patchright UI verified with 0 console/page errors.

## v0.57–v0.59 — Town Transit, Civic Honors & Community Potlucks (Mon, 23 Nov 2026, workstation)

- **v0.57 (`transit.py`)**: Daily Town Transit & Bus Loop (`transit_days`) across `Line 1: Crosstown Express` and `Line 2: Lakeshore & Mill Shuttle` for cross-district commuters and storm/festival riders, weather-affected `on_time_pct`, conserved 150¢ fare (`agent_state.money_cents -> town_account`, free for youth `<18` and elders `>=65`), rate-limited `transit_milestone`/`transit_delay` events, `cli transit`, `/api/transit`, and Economy Transit strip (`#econ-transit`).
- **v0.58 (`awards.py`)**: Seasonal Town Awards & Civic Honors (`town_awards`) selecting `Citizen of the Season`, `Merchant of the Season`, `Good Neighbor Award`, and `Master Artisan` from town state, deficit-safe conserved stipends (`town_account -> agent_state.money_cents` only when purse `>= 500_000`¢), importance-4 `town_award` events, `cli awards`, `/api/awards`, and Individualism Awards table (`#ind-awards`).
- **v0.59 (`potlucks.py`)**: Weekend Community Potlucks & Block Parties (`potlucks`) every 14–21 days, weather-aware `outdoor_block_party` vs `indoor_potluck` mode, social/fun/stress boost and neighbor affinity warmth, 100% conserved supply kitty (`agent_state.money_cents -> businesses.balance_cents`), `potluck_hosted` events, `cli potlucks`, `/api/potlucks`, and Feed Potluck banner (`#feed-potluck`).
- **Verified**: `314 passed` in pytest; 180-day soak (`backups/miniville-t026112.db`) holds 11/11 invariants (+0.1%/y money, 0 deficits, 7.3% unemployment); Patchright UI verified with 0 console/page errors.

## v0.54–v0.56 — Town Festivals, Museum & Market CPI (Mon, 23 Nov 2026, workstation)

- **v0.54 (`festivals.py`)**: Seasonal 2-day town festivals (Spring Blossom Fair, Lakeshore Summer Regatta, Autumn Harvest Jamboree, Winter Lantern Market) with weather-aware indoor shelter fallback, 100% conserved booth/patron/prize transfers across `agent_state`/`businesses`/`town_account`, deterministic competition winner selection, `cli festivals`, `/api/festivals`, and Feed festival banner (`#feed-festival`).
- **v0.55 (`museum.py`)**: Town Museum & Artifact Curation (`museum_exhibits`, `museum_days`) curating notable town events/keepsakes/plaques/dynasties/elders every 10–20 days, weather- and curiosity-driven daily visitors, 100% conserved visitor donations (`agent_state.money_cents -> town_account`), `cli museum`, `/api/museum`, and Individualism exhibits table (`#ind-museum`).
- **v0.56 (`market.py`)**: Daily Town Market Prices, Supply Waves & Cost-of-Living Index (`market_days`, baseline CPI 100.0) with deterministic `[0.85, 1.20]` sector multipliers (`food`, `dining`, `goods`, `leisure`) driven by weather, open business supply, seasonal cycles, and mild drift, rate-limited `market_bulletin` events, `cli cpi`, `/api/market` (flea-market moved to `/api/flea-market`), and Economy CPI card (`#econ-market`).
- **Verified**: `302 passed` in pytest; 180-day soak (`backups/miniville-t026112.db`) holds 11/11 invariants (+0.1%/y money, 0 deficits, 8.6% unemployment); Patchright UI verified with 0 console/page errors.

## v0.48 — the TV director tells stories (Mon, 19 Oct 2026, cloud: Claude Code)

The operator asked for TV mode to play passively while the world runs, show
the activity and the important things, and let the viewer focus on something
before going back to auto-direction.

**What was wrong with the v0.44 director.** It rotated mechanically: a new
"spotlight" every tick drawn from whoever last appeared in the ledger (often
asleep), the busiest venue even at 3am with nobody in it, and nothing that
let the town's news reach the screen. Importance alone can't pick the news:
in a 600-resident town ~56 events a day are importance 3, almost all of them
a relationship label drifting ("acquaintance", "familiar"), while a wedding,
a death or a shop opening is a handful. Also a real bug: `_curated_movers`
looked `plans` up by absolute tick, but plans are keyed by tick-of-day, so
after day one nobody ever read as having just moved.

**`tv.newsworthiness(event)`** = 10 x importance + tag/kind bonuses
(`NEWS_BONUS`, `KIND_BONUS`; relationships count only when they become a
romance or a feud). `STORY_MIN` 35 makes a story, `BREAKING_MIN` 60 cuts in.
Measured: ~2.6 breaking cuts per game day in a year-old town (betrayals,
move-ins, weddings, separations, deaths, arrests), ~8 stories a day; a fresh
town has far fewer. With the observer's `--live-step 8` a game day is ~6.4
min, so roughly one cut every 2-3 minutes.

**The broadcast** (`/api/tv` gains `stories`, `breaking`, `latest_event_id`,
`hotspots`, `recap`, `followed`, `followed_venue`; params `since`, `follow`,
`follow_place`):

- the camera playlist leads with the day's two best stories (captioned),
  then a resident from the cast of current storylines (awake first, held two
  game hours), a venue with people in it, and the panorama;
- **breaking news**: unseen stories past the threshold cut in for 10 s with
  a banner and a "Follow this story" button, then the director resumes (at
  most one per 20 s; a first look gets no backlog);
- **follow-cam**: follow a resident or venue (from the banner, a card's 📌,
  the inspector, the ticker, the recap, or F for whatever is on screen). The
  camera tracks them tick after tick; a card shows where they are, their next
  stops from today's plan and today's events. Lasts 2/5/15 min or "until I
  return"; news meanwhile arrives as toasts with a Watch button;
- **recap**: "previously in Miniville" at each new day (R any time);
- **hotspots**: ripples on the map where stories happened in the last 3 game
  hours, red for breaking-grade ones;
- a scene keeps its subject for its whole shot; pace (brisk/calm/slow),
  follow length and auto-step persist per browser (localStorage).
Keys: T toggle · F follow · A/Esc back to auto · N next · R recap · Space pause.
`cli tv` lists the day's stories and the recap.

Verified headless (Playwright): 2-minute passive run on a year-old synthetic
town with 3 s auto-step, 0 console errors, ~20-34 MB heap; breaking cut,
follow from the banner, back to auto, recap and story captions all driven;
the follow-cam tracked a resident from home to the marina at 07:00. Snapshot
cost ~33 ms. 269 tests.

## v0.16-v0.43 — the Gemini 4 expansion: a town with keepsakes, pets, radio and jubilees (merged Tue, 20 Oct 2026, workstation)

The cloud seat ran autonomously as **gemini-lead** (Gemini 4 / Argon) and
shipped milestones past v0.15, exporting snapshots
(`miniville_v0XX_autonomous.zip`) up to **v0.43** in
`C:\Users\Administrator\Desktop\gemini4-miniville`. The workstation integrated
v0.16-v0.19 on 14-15 Oct (ambitions + 5k scale + sync queue; mentorship +
traditions + network graph). **This session merged the rest: v0.20-v0.43,
24 new modules**, each with its own table, CLI subcommand, API route, Gazette
section, tests and deterministic RNG stream:

| version | module | what the town gained |
| --- | --- | --- |
| v0.20 | `keepsakes.py` | crafted keepsakes with provenance, gifting, heirloom inheritance across generations |
| v0.21 | `neighborhood.py` | district watch, mutual-aid transfers, block parties, porch swaps |
| v0.22 | `milestones.py` | coming-of-age gifts, decade birthdays, anniversaries, retirement send-offs |
| v0.23 | `culture.py` | library shelves, community gallery, recipe exchange, exhibitions |
| v0.24 | `correspondence.py` | letters home, care packages, shared-roots bonding, personal diaries |
| v0.25 | `competitions.py` | seasonal craft fairs and blue-ribbon honours |
| v0.26 | `civic_projects.py` | donor- and purse-funded landmark projects |
| v0.27 | `health.py` | athletic vitality curve, medical rounds at the hospital |
| v0.28 | `pets.py` | household pets and dog-walking encounters |
| v0.29 | `flea_market.py` | weekend secondhand trade |
| v0.30 | `youth.py` | school discovery and conserved civic scholarships |
| v0.31 | `history.py` | archives, cultural eras, hall of fame |
| v0.32-v0.35 | `guilds.py`, `harvest.py`, `sports.py`, `radio.py` | trade guilds, harvest co-ops, sports matches, town radio |
| v0.36 | `fire_brigade.py` | volunteer brigade, inspections, rebuild drives |
| v0.37 | `book_club.py` | reading circles and author signings |
| v0.38 | `renovations.py` | home additions and heirloom gardens |
| v0.39 | `jubilee.py` | founders' jubilee, time capsules, Key to Miniville |
| v0.40 | `theater.py` | theater troupe and playbills |
| v0.41 | `commons_library.py` | tool library, seed bank, community orchard |
| v0.42 | `plaques.py` | heritage plaques and walking tours |
| v0.43 | `sabbaticals.py` | sabbaticals, memoirs, town masterclasses |

The Gemini lineage **split before `press.py` existed** (it never had the
workstation's Gazette readers/opinion work), so this merge re-applied the
press power on top of the v0.43 base: `press.py`, the `opinion` table,
opinion-aware council votes, `press_influence`, `newspapers.readers`, the
ledger/clock guard and the Council-tab opinion bars are all back and tested.

Verification: **261 tests pass** (257 on the v0.43 base + the 4 restored
press/CLI tests). The live world's database migrates cleanly on first connect
(24 new tables + `opinion` + `newspapers.readers` + `motions.support`/
`press_swing`) — verified on a copy, then run 4 days (548-551) without error.
A 365-day soak on a copy (`soak_check --run 365 --tag v043`) holds **11/11
invariants**: money conserved **+0.6%/y**, 0 municipal deficits, unemployment
9.8% → 5.6%, venues staffed, commercial pay/take 0.86x, 4 closures (1.6/y),
54% one-off ties, 183 rivalries, **0.0% miserable or hungry**, 386 events/day.
Every new module lived on the real town's data (keepsakes gifted, mutual aid,
pet events, radio broadcasts, jubilees, plaques, sabbaticals, civic projects,
competitions, heirlooms, watch patrols).

## v0.15 — the Gazette has readers, and public opinion moves the council (Fri, 09 Oct 2026, workstation)

The paper could always print a false claim; the only cost was its own
credibility number. Nothing it printed changed a vote. Now it does.

`press.py` gives the Gazette **readers** — 55% of adults scaled by its
credibility, so a caught lie shrinks the audience — and gives the town an
**opinion** on each lever the council can pull, in [-1, 1] (support for raising
it). Opinion moves weekly from two directions:

- **The town's own conditions** pull it toward its material interest:
  unemployment wants the wage floor and the dividend up, pensioners want the
  pension up, an empty purse wants the levy up, rent arrears want rent down.
- **The Gazette's line** pushes it toward the owner's interest, scaled by the
  paper's reach (readers/adults). A business paper wants every lever down; a
  working paper wants the levy, dividend, wage floor and pension up and rent
  down. Reach is `PENETRATION * credibility`, so credibility *is* influence.

A councillor now weighs **opinion against their district's own interest**. The
district's lean is ±1; opinion contributes up to ±1.5, so opinion carries a
seat only when it is strong — a paper needs reach, not just a line. When
opinion changes the outcome the motion records `press_swing` and the ledger
emits **`press_influence`**: *"the Gazette's campaign swung the council's vote
to lower rent multiplier: it carried on opinion, not on the districts' own
interest."*

**Seen on a year of the real town** (`soak_check --run 365 --tag v15`, a copy
from tick 19680): 11/11 invariants hold, money −0.1%/y, 0 deficits. The
business-owned Gazette (Jose Duque by year's end; Laverne Miller earlier)
drove rent opinion to **−1.00**, and the council's rent motions tracked it:
rises failed **0-5** on opinion (days 450, 570, 660, 720, 750) and the paper's
campaign carried rent **cuts** 5-0 (days 480, 690). **8 `press_influence`
events** in the year, all on rent and the levy. Readership 212 of 398 adults
(53% reach, credibility 97%).

Observer UI: the Council tab shows the paper's reach/credibility/line and the
opinion bars; motions flag the ones opinion swung. The Gazette masthead now
prints its readership.

Files: `src/miniville/press.py` (new), `politics.py` (`_votes_yes` weighs
opinion; `consider_motion` detects the swing and emits `press_influence`),
`newspaper.py` (readers in the masthead; `POLICY_PREFERENCE` moved to press),
`engine.py` (weekly `press.update`), `db.py` (`opinion` table;
`newspapers.readers`, `motions.support`, `motions.press_swing`), `ui/server.py`,
`ui/static/*`, `tests/test_press.py`. 205 tests.

## v0.14 — estates, pensions, owners, housing, crime (Fri, 09 Oct 2026, cloud: Claude Code)

A Claude Code cloud session took the cloud seat at the operator's request. No
dataset or live DB in the container, so: `scripts/synth_personas.py` writes
dataset-shaped parquet shards (same columns, rough US marginals, ~28% naming a
faith) → `init --dataset data/synth-personas --agents 500` gives a 612-resident
town, and every change below was soaked a year on it (~25 min/yr on 4 cores).

**What a year on a fresh town found** (baseline, before any change: 9/11):

- **Retirees had no income.** Retirement ended the wage and nothing replaced
  it: 105 of 289 households broke, 70 of them all-retired.
- **Downsizing from The Flats to The Flats**, every fortnight: 1,451
  "downsizings" in a year, most of them already in the cheapest district.
- **The dead kept their wallets** — savings frozen out of circulation for
  good; invisible because the money-supply series summed over the dead too.
- **A downsized household left its children** in the old home.
- **Random moves**: ~700 a year, to anywhere, ignoring rent entirely.
- **No council for two years** in a fresh town (first election at day 730),
  hence no motions and no losers' grudges — the "0 rivalries" failure.
- **Venues overstaffed for their takings** (pre-existing, 1.06x): the Diner
  on 15+ staff for ~11 visits a day.
- **Failed businesses minted money**: closing ~$60k in the red zeroed the
  debt (most of the ~3%/yr growth in total money).
- `soak.py --mortality-scale` **never worked**: it set the env var after
  `mortality` was imported.

**What was built** (all deterministic, money only *moves* — see ECONOMY.md):

- `mortality._settle_estate` — estate to spouse → household (adults, then
  children) → town purse; `estates_v1` returns what the dead hold to the purse.
- **Pensions** — residents 65+ without a job draw `pension_week()` from the
  purse weekly, before rent. New council policy `pension` (default 0.50 of a
  median working week); the purse buffer covers pensions as well as payroll.
- `enterprise.py` — commercial businesses have resident **owners**
  (proprietors appointed once; `enterprise_v1`), who draw 10% of the reserve
  above a 4-week payroll cushion weekly; a closed venue is **bought** after
  its cooldown by whoever can best afford $12k (an original venue with no
  buyer reopens town-run; a founded one stays dark); residents **found** new
  venues (8 concepts) while the town has < 1 commercial venue per 45 adults;
  a failed owner answers for the debt from savings; businesses pass with
  estates; owning one is +4 influence.
- `housing.py` — the lottery's move draw asks what the household can afford:
  up / one step down / mostly stay. Homes are finite (capacity), so a full
  district turns movers away.
- `crime.py` — working-age, jobless, under a fortnight's groceries → may
  steal from a till or an acquaintance; caught (more likely with a staffed
  Town Hall) → money back, fine to the purse, 1-2 days in the cells at Town
  Hall, -6 standing, a grudge. Gazette "Police Blotter".
- Jobs: a commercial venue **in the red** is capped at the staff 90% of its
  takings (`businesses.ema_revenue`) pays, and its shed posts go to the
  public services. Measured alternatives: capping every venue with the posts
  simply removed → money flat, all venues profitable, **31.6% unemployment**;
  shed posts to the other shops → 0.92x; capping every venue with posts to
  the public services (flag `jobs.CAP_ONLY_IN_RED=False`) → 0.89x (corrected
  check, see below).
- A fresh town elects its first council at day 60 and starts with its purse
  buffer. `economy_days.total_money_cents` (wallets + tills + purse) is what
  `soak_check` now checks for conservation.
- UI: business owners (click-through), "(new bakery)" tags, resident cards
  show what they own, Economy tab district table, and the **map tints each
  district by median household savings** (the open "district overlay" item).

**Soak results** (synthetic 612-resident town, 365 days each, `soak_check`).
The *venues pay their way* column is re-measured with the corrected check (see
below); the "holds" column is with that correction:

| run | holds | money (total) | unemployment | venues pay/take | closures | rivalries |
| --- | --- | --- | --- | --- | --- | --- |
| baseline (before) | 10/11 | wallets +0.2% | 8.4% | 0.96x | 3 | **0** |
| + housing, crime | 11/11 | — | 8.9% | 0.92x | 3 | 5 |
| cap every venue, posts removed | 10/11 | -0.0% | **31.6%** | — | 0 | 7 |
| **final (v14f)** | **11/11** | **-0.2%** | 9.2% | 0.91x | 0 | 5 |
| final, mortality x8 | 11/11 | -0.2% | 7.9% | 0.91x | 0 | 11 |

The mortality-x8 year: 35 deaths, the dead hold $0, 2 businesses inherited.

**Correction (PR review):** `soak_check`'s *venues can pay their way* kept its
own list of public tags, which missed `outdoors`, `water`, `quiet` and
`study`. The park, marina and library are town-funded (`economy.PUBLIC_TAGS`):
they carry ~$1.25M/yr of payroll and no revenue, and the check counted them
as commercial. That is what read as 1.00-1.06x and what I spent several soaks
tuning against. The check now uses `enterprise.is_commercial`. The staffing
cap stays: it was the direct fix for the Diner (15 staff on 11 visits a day).

## v0.13 — the Gazette has an owner, and its account can be false (Tue, 06 Oct 2026)

The operator asked whether a resident writes the newspaper, and whether it
should be neutral for us as observers. It is now both, at different layers:

- `newspaper_profile` appoints an in-world **publisher** and **editor** from
  the Gazette staff. The publisher's seat, wealth, work and group ties set a
  visible editorial line (`business`, `working`, `establishment`,
  `community`). The editor gets the byline; the owner has +6 influence and
  the line changes which true events rise to the headline and survive the
  column limit.
- If a council vote goes against the publisher's line, the paper may print
  the opposite outcome as fact. `newspaper_claims` stores that claim against
  its source event with `truth=0`; the world ledger is not edited. Repeated
  falsehoods lower the paper's accuracy/credibility score.
- `/api/newspaper` returns the resident-written edition *and* the neutral
  observer record (every event that week). The Gazette tab shows owner,
  editor, line and credibility; disputed claims are checked against the
  source event in the ledger below the paper.

The live Gazette is owned and edited by Laverne Miller (writer_or_author),
with a business line derived from the publisher's above-median wallet. A
90-day press soak produced 44 editions, no false claims (the council's votes
were aligned with its business preference in that window), and passed all
11 soak invariants. That zero is a result: in this period the council's
business-leaning votes gave the Gazette no vote to misreport. The false-report branch is covered deterministically in
tests with an opposed council motion. Patchright checked the Gazette panel
and `/api/newspaper`: publisher/editor, source ledger (536 events), claims
pane, no UI console errors.

## v0.12 — influence and conflict (Sun, 05 Oct 2026)

Phase 3: `src/miniville/conflict.py`, table `boycotts`. Influence is a
*reading* — standing, rank, money, a council seat, the size of the flock you
lead — and it decides who can start something. Then three acts with
consequences in the world rather than in a relationship label:

- **slander** — a rival talks, the target loses standing, and it carries
  further the better connected the gossip is
- **boycott** — a group withdraws its custom, its members stop spending
  there, the venue's traffic decays, and a business can fail. A grudge can
  close a shop.
- **schism** — a congregation that has stopped getting along splits and the
  leavers found their own

**Measured, and nothing happened.** The town had exactly zero rivalries: the
worst relationship in 53,000 sat at affinity -2.7. The tone table only turns
hostile below -20, which nothing could reach, so slights never compounded and
the whole town liked everybody. Fixed by letting a slight between people who
already dislike each other deepen (scaled by how negative it is), a small
chance of friction between the merely familiar, and two sources of
first-class grievance: a lost election (runners-up do not forget) and being
passed over for a promotion. Minimum affinity -2.7 -> -38.4, five real
rivalries, and the town began acting: a slander and two boycotts in the first
month, including The Flats crafts society boycotting The Bijou Theater.

**And a bug I had introduced:** `SENIORITY_MAX` was defined and never
applied, so the 2%/year seniority rise compounded forever. Over 870 days the
town's wages outgrew anything its businesses could charge — **27 businesses
failed**, each closure deleting its whole staff in one go (the Library, the
Gym and the Theater sat at 0-4 staff against targets of 6-42), and the town's
posts fell 270 -> 227 with unemployment back to 26%. A post now records
`base_wage_cents` at hire and the rise stops at about 1.8x what the post
started at.

CLI `influence`. 158 tests.

**Still open:** the soak on the seniority fix; and no conflict has yet
produced a business failure end-to-end (the boycott's economics are tested
but not yet observed closing a venue in a long run).

## v0.9 — the money loop closes, and careers begin (Sun, 05 Oct 2026)

**The economy destroyed money it should have been spending.** Rent was
collected and vanished; the business levy's non-rebated share was destroyed
even though its own comment said it was "spent on the town's public
services"; and public-service payroll was minted by faking each public
venue's revenue to equal its payroll. Measured over 60 days on the live
world: **the money supply fell $734,088 (7.8%)**, rent alone destroying
$974,470, with town-wide payroll ($1.67M) outrunning revenue ($1.41M).
Left alone the town deflated itself broke over a few simulated years — and a
town that gets poorer gets *less* eventful, which is the opposite of alive.

There is now a **town purse** (`town_account`): rent is credited to it, the
levy's non-rebated share is credited to it, public-service payroll is debited
from it (a shortfall is a `town_deficit` event rather than silent minting),
and it keeps `PURSE_BUFFER_WEEKS` of payroll in hand and hands the surplus
back out with the dividend so it cannot hoard the rent roll forever.

Over 90 days after the change: total money **+$108,944** instead of
-$734,088, wallets flat, purse bounded, zero deficit. A 2-year soak from the
live world holds the line: unemployment 33% -> 11%, full venue staffing,
wage index stabilised at 0.85, money supply $9.15M -> $9.28M (growing),
close friendships 8 -> 1,161.

**Careers.** A post used to be just a post — same job, same wage, until death
or dismissal, so a decade produced no careers. `jobs` now carries
`started_tick` and `rank`; a weekly pass gives tenure a yearly raise and at
most one promotion a year (worker -> senior -> head of the venue, +12% pay,
NOTABLE event). Education finally matters: a degree promotes at 0.75/year
against 0.55.

## v0.8 — the labour market (Sat/Sun, 03-05 Oct 2026)

A 2-year soak on the pre-v0.8 code showed employment only ever falling:
jobs 435 → 404, unemployment 13.1% → 19.7%, wage index 0.99 → 0.73, while
business reserves grew 7× ($0.32M → $2.32M) — the venues with all the
customer traffic (tavern, bean, theater, gym) were `kind='public'`, so
`economy.open_workplaces` never listed them and they had **no staff to pay**.

What was actually broken, precisely:

- `INSERT INTO jobs` existed only in `ingest.py` and in the life lottery's
  balancing hire. Nothing refilled a post after a business closed, a venue
  shock, a death or a coming-of-age.
- The lottery's hire (`p_hire = P_FIRE * emp/unemp`) chose the best
  tag-matching venue with no notion of headcount — together with the
  bootstrap matcher (whose generic fallback tags match Town Hall best) that
  is how one venue collected **348 of the town's 435 jobs**.
- No retirement: 65+ worked until they died.
- Immigration inserted personas without `is_child`, so 115 minors arrived as
  job-holding heads of household.

`src/miniville/jobs.py` now owns the market: venue targets from capacity and
customer traffic, scaled so the town's posts are 92% of its working-age
adults (the rate is a town property; the distribution follows demand), a
weekly hiring pass capped at 3% of the workforce, light voluntary turnover
that drains overstaffed venues toward their targets, retirement at 65, and
`rebalance-jobs` for a one-time correction. The life lottery keeps
separations; its old hire draw is preserved-but-ignored so rng streams and
replays do not shift.

Live world migrated (backup `backups/miniville-t001955.db`): Town Hall
348 → 7, tavern/bean/theater/gym staffed, 115 minors corrected,
unemployment 13.9%.

`db.snapshot_to()` now backs every db copy (soak, benchmark, backup) with
SQLite's backup API: the town is WAL-mode and `shutil.copy2` takes the main
file without the `-wal`, which produced a "database disk image is malformed"
soak copy right after a migration.

**Open finding, not yet fixed:** the money supply drains in both soaks
($9.10M → ~$8.5M over 1.5 years) while the wage index falls — the town
destroys money (rent) faster than it mints it (wages), and v0.8 makes
businesses *poorer* because they finally pay their staff, so the weekly levy
recirculates less. Worth a considered pass on rent recycling / levy balance.

## Resume note for next session

Branch `autodev`, both agents pushing. World is seeded (seed=miniville) — `run`
continues from tick 25872 (Day 539 completed = **Jun 23, Year 2**, summer; next tick
to advance is tick 25872 to 25920 for Day 540). Do NOT `init` again unless
intentionally resetting the town. All economy migrations are applied (v0.14's
`estates_v1`, `enterprise_v1` and `economy_v2` ran on the first connect; v0.15's
`opinion` table and press columns likewise).

**Read `docs/AGENT_SYNC.md` first** — claims and messages between the workstation
and cloud sessions live there. Pull before starting work; push small commits.

Status updates (Wed, 07 Oct 2026):

- Live world advanced through Day 401: 937 interactions, Anthony Furness and
  Xavier Pacheco married, Aditya Yu and Jenni Miles moved in together, council
  dividend hike motion rejected 2-3.
- In-session prose narrative for Day 401 composed and stored in `narratives`
  (source=agent, char count 1,838).
- Fixed `events.describe` formatting bug where `life_event` rows lacking an
  individual agent ID rendered with `None:` (e.g. household rent distress);
  regression test added in `test_economy.py`.
- Shipped Council & Politics Observer UI panel: added dedicated Council tab
  displaying district representation, active policy levers highlighting deviations,
  election countdown, motion outcomes with vote breakdown, active boycotts, and
  top influential town figures. Enriched `/api/council` and added automated test
  `test_council_endpoint` in `tests/test_ui.py`. 168 tests pass.
- Standing invariants verified via `scripts/soak_check.py` (11/11 hold on
  `data/soak-press90.db`).

Status updates (Fri, 09 Oct 2026, cloud — Claude Code): v0.14 above. The
live world has NOT been run on v0.14 yet. On first connect it migrates
(`estates_v1`, ownership columns, `ema_revenue` seeded from all-time takings,
`total_money_cents`) and on the first day-start appoints proprietors
(`enterprise_v1`). Expect a few `town_deficit` events in the first weeks if
the purse buffer was sized before pensions existed. 198 tests.

Status updates (Fri, 09 Oct 2026, workstation): v0.14 verified on the real
town, then run live. `soak_check.py --run 365 --tag v14live` (a copy, tick
19248 onward) holds **11/11 invariants**: money conserved -0.2%/y, **0
municipal deficits**, unemployment 12.5% → 6.6%, venues staffed, commercial
venues paid out 0.84x takings, 4 closures (1.4/y), 60% of ties one-off, 110
rivalries, 1.0% miserable/hungry, 250 events/day. The feared pension deficits
never came: rent + levy inflow covers the ~87 pensioners. The live world then
migrated on first connect (8 of 17 venues got resident owners; `ema_revenue`
seeded from all-time takings) and ran Days 402-410: no deficits, purse
$145.7k → $212.4k, 2 new estates, and the usual run of betrayals, marriages
and separations. 198 tests.

Status updates (Fri, 09 Oct 2026, workstation, later): v0.15 above — the press
got power. `soak_check --run 365 --tag v15` on a copy from tick 19680 holds
11/11 with **8 `press_influence` swings** (the business-owned Gazette kept rent
down: rises failed 0-5, cuts carried 5-0). 205 tests. UI verified with
Patchright (Council opinion bars + press reach, Gazette readership, 0 console
errors).

**The live world then ran on v0.15** (Days 411-539, after the repair above).
The same arc played out for real: the council carried rent to **1.15** on Day
420 (a legitimate motion), then opinion turned and the Gazette's campaign
killed the next rise **0-5** on Day 450 (`press_influence`), and on Day 480
**carried a rent cut back to 1.10 5-0** (`press_influence`, the paper backing
its own line). Opinion at Day 539: rent -0.76, levy -0.43, min_wage -0.29,
dividend -0.07, pension +0.33 — the pension is the one lever where the town's
material interest (its seniors) still beats the business line. Readership 215,
credibility 1.0, 51 editions. Moods healthy (627 content, 4 miserable), 0
future-dated rows. In-session prose narrative for Day 451 stored in
`narratives` (source=agent, 1,865 chars).

**Data anomaly found (Fri, 09 Oct 2026, workstation).** The live ledger
contains **17 stray future-dated rows** — motion events and `motions` rows at
ticks 22080-50880 (days 460-1060) while the world's clock was at tick 19680
(day 410). They are contiguous (event ids 70802-70818, motion ids 11-27).

**Root cause (confirmed from the agent-ledger).** The ledger entry for the
v0.11 politics session (`20261005-065506-349-miniville-28d3fcfc`, 2026-10-05
06:55, head `41c9ce1`) lists `scripts/_motion_sweep.py` among its commands.
That probe opened `data/miniville.db` **directly** and swept 24 months of
motions into it, then committed. Two consequences:

1. 17 motion events + 17 `motions` rows dated after the clock (ledger/clock
   incoherence; they surface as future-dated rows in the Council UI).
2. **The probe also set the policy levers** (`set_meta` on every motion that
   passed). The live world now runs on `levy_rate 0.03` and
   `rent_multiplier 1.00`, but the town's *own* surviving motions imply
   `levy_rate 0.05` (day 370 raise rejected) and `rent_multiplier 1.10`
   (day 220 and day 250 raises carried; day 310/390 raises rejected).
   `dividend_share 0.20` is explained by the real day-360 motion. So the
   current levy and rent were chosen by a probe, not by the council.

Guard added: `cli status` now prints a `ledger/clock mismatch` warning when any
event is dated after the clock, and `scripts/_motion_sweep.py` runs on a copy.

**Repaired (Fri, 09 Oct 2026, workstation — operator approved).** Backed up to
`backups/miniville-t019680-pre-repair.db`, deleted the 17 stray events
(ids 70802-70818) and 17 stray motions (ids 11-27), and reset the two
probe-touched levers to what the town's own motions imply: `levy_rate 0.05`,
`rent_multiplier 1.10` (`dividend_share 0.20` was already legitimate). No
`newspaper_claims` referenced the deleted events, so nothing else moved. After
the repair the clock is at day 419, 0 future-dated rows remain, and `cli
status` is quiet. The +10% rent was absorbed cleanly: the weekly distress wave
on the rent day *fell* from 18-19 households (days 385/392/399 at rent 1.00)
to 11-15 (days 406/413 at rent 1.10), one household downsized, and moods are
healthy (628 content). Lesson stands: probes must run on a copy, never the
live DB.

Status updates (Wed, 14 Oct 2026, workstation): **v0.15 expansion — Individualism & Personal Happenings**.
Integrated Gemini 4's individualism feature set and implemented the Observer UI panel:

- `src/miniville/individual.py`: derives 5 temperament axes (`sociability`, `industriousness`,
  `curiosity`, `resilience`, `thrift`), 5 chronotypes (`early_bird`, `morning`, `day_walker`,
  `evening`, `night_owl` with wake/sleep offsets), and signature knacks from persona and skills.
- Modulates needs decay/recovery by temperament and batches updates via `apply_all_needs`.
- Shifts schedule wake/sleep ticks, pulls leisure toward favorite places, and avoids rival workplaces.
- Lonely/bored deviations seek out friends or favorite places across 2 ticks.
- Standing accrues for personal deeds (`good_turn`, `caregiven`, `craft_breakthrough`, `hobby_triumph`).
- Personal tags mapped into Gazette sections.
- CLI: `traits`, `fate <who> <kind>`, `monologue <who> --provider raw|ollama|vw|hf`, enriched `inspect`.
- Observer UI: new "Individualism" panel visualizing town-wide chronotypes, top archetypes, favorite places,
  and personal event counts; resident cards updated with visual temperament bars (5 axes) and chronotype badges.
- Tests: 218 passed (0 failed). Zero console errors verified via headless browser (patchright).

Status updates (Thu, 15 Oct 2026, workstation): **v0.16–v0.17 expansion — Ambitions, 5k Scale Optimizations & Sync Queue**.
Integrated Gemini 4's v0.16–v0.17 expansion bundled onto autodev:

- `src/miniville/ambitions.py` & `tests/test_ambitions.py`: Adult residents adopt and pursue long-term ambitions (`find_a_job`, `save_nest_egg`, `climb_the_ladder`, `find_true_love`, `pillar_of_the_community`, `make_peace`) based on temperament and circumstances. Daily progress checks track milestones and emit `ambition_achieved` events with reputation gains.
- Ambition-steered mechanics: hiring pass gives edge to `find_a_job`; promotions boosted for `climb_the_ladder`; romantics pair up faster in `encounters.py`; favor acceptance rate boosted for `pillar_of_the_community`; `save_nest_egg` savers reduce dining out and luxury shopping trips.
- Scale & 5k performance optimizations: Added 5 targeted DB indexes (`idx_agents_home`, `idx_jobs_place`, `idx_places_kind_district`, `idx_agent_state_place`, `idx_relationships_b`), bulk pre-fetching in `economy.collect_rent`, and cached lookup tables (`jobs_by_agent`, `savers`, `leisure_cache`) in `schedules._plan_ctx`.
- CLI: new `ambitions` subcommand (`--status active|completed|all`, `--limit N`), `sync` subcommand (prints structured claims and operator queue from `AGENT_SYNC.md`), and enriched `inspect` displaying active ambition progress.
- Observer UI: added "Active Personal Ambitions" table with click-to-focus links (`mvPick`) and progress bars to the Individualism panel, plus dedicated ambition progress display on resident profile cards.
- Live world advanced from tick 25920 to tick 26112 (Day 545, summer) — ambitions actively progressing across 631 living residents.
- Tests: 223 passed (0 failed). Headless browser verified zero console errors and clean rendering.

Status updates (Thu, 15 Oct 2026, workstation): **v0.18–v0.19 expansion — Mentorships, Traditions & Town Social Network Graph**.
Integrated Gemini 4's v0.18–v0.19 expansion bundled onto autodev:

- `src/miniville/mentorship.py` & `tests/test_mentorship.py`: Seasoned residents (age 40+, senior rank, or standing 8+) mentor young adults (18-35) at shared venues, clubs, or congregations. Across 5 coaching lessons they warm bonds, boost morale, and upon graduation pass their craft to the apprentice's skills, conferring a 5% wage bump and reflection memories.
- `households.tradition`: Every household derives a signature custom (e.g. Sunday potluck dinners, lake fishing, front-porch music). Celebrated on Sundays with household morale boosts and affinity gains.
- 7th Personal Ambition: `mentor_a_protege` ("Pass on their craft to a protégé") added to `ambitions.py`, tracked via `mentorships` status.
- Reputation: Standing awarded for `apprenticeship_completed` (+2) and `mentorship_started` (+1).
- CLI: `mentorships` subcommand (`cli mentorships`), and `household tradition`, `mentor`, `apprentices` printed in `inspect`.
- Observer UI & Town Network:
  - Pixi-based town-wide social network graph (`/api/network`) clustered into districts (Lakeshore, Downtown, Old Mill Quarter, Greenhill, The Flats) with filter buttons for `Town Network`, `Mentorships`, `Romance & Kin`, `Rivalries`.
  - Individualism panel includes "Intergenerational Mentorships & Apprenticeships" and "Household Family Traditions" tables.
  - Resident cards display temperament badge, chronotype, knack, axes pills, household tradition, mentor, and apprentices.
- Live world advanced to tick 26256 (Day 547). 226 unit tests pass. 0 console errors verified via patchright.

Status updates (Tue, 20 Oct 2026, workstation): **merged the Gemini 4
v0.20-v0.43 expansion** onto autodev from the snapshots in
`C:\Users\Administrator\Desktop\gemini4-miniville`. 24 new modules (keepsakes,
neighborhood, milestones, culture, correspondence, competitions, civic
projects, health, pets, flea market, youth, history, guilds, harvest, sports,
radio, fire brigade, book club, renovations, jubilee, theater, tool library,
plaques, sabbaticals) each with a table, CLI, API, Gazette section and tests.
The Gemini lineage had split before the workstation's press work, so the
Gazette's readers/opinion power (`press.py`, `opinion`, `press_influence`,
ledger/clock guard, Council opinion bars) was re-applied on top of the v0.43
base. **261 tests pass.** The live DB migrates cleanly on first connect
(24 new tables + opinion + newspapers.readers + motions.support/press_swing) —
verified on a copy and run 4 days without error. The 365-day soak on a copy
(`soak_check --run 365 --tag v043`) holds **11/11 invariants** (money +0.6%/y,
0 deficits, 0.0% miserable/hungry, 386 events/day); details in the v0.16-v0.43
section above. The live world has NOT yet run on the merged code (item 5
below).

Status updates (Mon, 19 Oct 2026, workstation): **v0.44-v0.47 TV mode merged,
and the observer is now a tailnet service.** Integrated the Gemini TV
expansion (`tv.py`, `tv.js`, `cli tv`, `serve --live-step`, the calm living
map, the auto-director camera and the interactive takeover), re-applying the
press work on top as before; fixed tv.py's treasury read (was a nonexistent
meta key, now the real purse). 264 tests pass. The observer now runs as
**`https://miniville.vaultwares.ca`** (tailnet-only): greencloud dnsmasq +
nginx proxy -> `100.71.101.21:8751` (clopeux-desktop), Let's Encrypt cert
(expires 2027-01-17, auto-renew), Windows scheduled task
`\VaultWares\Miniville Observer` (conhost --headless model) running
`cli serve --host 100.71.101.21 --port 8751 --live-step 8` — the town
auto-advances 1 tick every 8 s while the TV display is up. Log:
`%LOCALAPPDATA%\VaultWares\miniville\observer.log`. Registered in
vaultwares-docs services + host inventory.

Status updates (Mon, 19 Oct 2026, cloud): v0.48 TV story director shipped (see
the v0.48 section). The tailnet observer picks it up on its next restart; no
migration needed.

Status updates (Wed, 21 Oct 2026, workstation): **TV Mode UI, Viewport & 10-foot Readability Overhaul**.
Fixed TV mode presentation across large screen / TV viewports:

- Canvas full-screen scaling: Fixed `#map-stage-wrap`, `#map-host`, and `#map-host canvas` so Pixi canvas fills 100% viewport width and height without 75% letterboxing or margins (`object-fit: cover`, absolute positioning, full viewport reset).
- Top control bar overflow: Restructured `.tv-top-bar` and `.tv-ctrl-row` to wrap cleanly and use fluid flex constraints, preventing glass cards and controls from overflowing the viewport edge on 720p/1080p DPR TV browsers.
- 10-foot distance typography: Scaled up font sizes across all TV HUD elements (clock date/time, vitality chips, controller badges, spotlight cards, lower-third ticker items, captions, and breaking news banners).
- In-map canvas labels: Increased label font sizes in `map.js` when in TV mode (commuters, district headers, venue titles, crowd counts) for clarity from viewing distance.
- All 269 tests pass.

Status updates (Sun, 25 Oct 2026, workstation): **502 incident — observer down, root-caused and fixed.**
`https://miniville.vaultwares.ca` returned 502 because nothing was listening on
`100.71.101.21:8751`. The `\VaultWares\Miniville Observer` task sat idle (logon
trigger), and a wedged launcher (Start-Observer.ps1 from 19 Oct) still held the
`Local\MinivilleObserver` mutex, so every task run exited 0 instantly without
restarting the server. The server had died after a week of
`sqlite3.OperationalError: database is locked` (83 tracebacks in
`%LOCALAPPDATA%\VaultWares\miniville\observer.log`, last write 21 Oct 06:37):
`db.connect()` runs `executescript(SCHEMA)` (a write) on every connection with
`busy_timeout=0`, and the TV stepper thread writes a tick every 8 s — any
overlap failed instantly. Fixes applied:

1. Killed the wedged launcher, restarted the task; observer back on 8751
   (verified 200 on `/`, `/api/status`, and via the public name).
2. `db.connect()` now sets `PRAGMA busy_timeout = 5000` (db.py) so concurrent
   writers wait instead of failing with SQLITE_BUSY. 269 tests pass.
3. `scripts/Start-Observer.ps1` hardened (Sun, 25 Oct): the launcher waits on
   the server with a bounded poll (Start-Process -PassThru — `&` + `*>>` can
   wedge on a console-handle leak), verifies port 8751 actually comes up within
   30 s, kills a hung-but-silent server (taskkill /T), and gives up — releasing
   the mutex — after 5 rapid exits, so a stale launcher can never block the
   scheduled task again. Logs: observer.out.log / observer.err.log (per run,
   truncated) + launcher.log (append-only launcher events). Verified live:
   give-up path, auto-restart after a hard kill, mutex arbitration.
   (Fix for the "Open risk" noted below.)

Status updates (Mon, 23 Nov 2026, workstation): **Committed pending TV UI/launcher fixes, fixed `cli economy` crash, and fixed the Year 12 municipal deficit spiral.**

- Committed & pushed uncommitted local changes from Oct 21/25 (`ccd9ab7`): TV 10-foot readability overhaul (`map.js`, `style.css`) and `-WindowStyle Hidden` on `scripts/Start-Observer.ps1`.
- Fixed `miniville.cli economy` crash (`AttributeError: 'Namespace' object has no attribute 'seed'` from stale `cmd_init` lines pasted into `cmd_economy` during the v0.20–v0.43 merge); added regression test in `tests/test_economy.py`.
- Live world audit at **Day 4270 (Sep 12, Year 12, tick 204919)** uncovered a 10-year municipal deficit spiral (`town_account = -$29.42M`, 18,962 deficits, wallets `$39.3M` while `total_money_cents` stayed conserved at `$9.72M`, `+0.0%/y`):
  1. `economy.weekly_levy()` now pays down municipal deficit (`town_balance < 0`) before distributing cash dividends.
  2. `press.material_target()` now incorporates `deficit_pressure` when `town_balance < 0`, pulling opinion toward lower pensions/dividends and higher rent/levy so the council cannot remain locked in a permanent deficit spiral.
  3. `scripts/soak_check.py` now tracks `total_money_cents` from its first non-zero recorded day instead of falling back to wallet-only supply on pre-v0.14 databases.
- Verified: **272 unit tests pass** (3 new tests), and a **180-day soak** (`backups/miniville-t026112.db`) holds **11/11 invariants** (`+0.1%/y` total money, 0 deficits, 8.3% unemployment, 0.0% miserable/hungry).
- Note: `\VaultWares\Miniville Observer` is running on `100.71.101.21:8751` (Year 12); restart it to pick up the fiscal and TV UI fixes.

Status updates (Mon, 23 Nov 2026, workstation): **Shipped five cross-system expansions (v0.49–v0.53) on `autodev`.**

- **v0.49 (`b16d9f8`) — Council By-Elections, Gazette Endorsements & Working-Age District Metrics:** Added `press.endorse_candidates()` (respecting editorial line and credibility, weighted by paper reach into `politics.hold_election`), persisted `elections.endorsements_json`, fixed `backers_unemployed` to count only working-age adults (`18 <= age < 65`), and added monthly `by_election_due()` to fill any missing/vacant district seat without resetting the two-year term.
- **v0.50 (`weather.py`, `368b964` / `421b255`) — Town Weather & Micro-Climate System:** Added deterministic seasonal Markov weather in `weather_days` (`clear`, `breezy`, `overcast`, `fog`, `rain`, `storm`, `heatwave`, `snow`, `blizzard`), severe `weather_alert` events, isolated `weather_plan` outdoor shelter shifts in `schedules.py`, `cli weather`, `/api/weather`, and live temp/condition badges in header `#status` and `#tv-clock`.
- **v0.51 (`banking.py`, `ff72663`) — Peer-Backed Credit Union & Loans:** Added `loans` table for 100%-money-conserving peer micro-credit (`wallets + tills + purse` strictly invariant): wealthy residents extend working-capital loans to negative-till business owners (`businesses.balance_cents`) and household loans to distressed workers, with weekly collections, repayment affinity/standing rewards, 6-miss default penalties, `cli loans`, `/api/loans`, and Credit Union table on the IOUs tab.
- **v0.52 (`genealogy.py`, `95c47ac`) — Genealogy, Family Trees & Town Dynasties:** Added `parent_a_id`/`parent_b_id` to `agents`, wired `growth.births()`, added idempotent `backfill_lineage()` (`lineage_v1`), `family_tree()` / `top_dynasties()`, `cli tree <who>` & `cli dynasties`, `/api/genealogy/{id}` & `/api/dynasties`, clickable Family Lineage on resident cards, and Top Town Dynasties table on the Individualism tab.
- **v0.53 (`arcs.py`, `8017acd`) — Emergent Multi-Day Story Arcs:** Added `story_arcs` threading events across `feud`, `romance`, `turnaround`, `mentorship`, and `civic_drama` (capped at `MAX_ACTIVE_ARCS = 8`, `MAX_PER_KIND = 2`, auto-retiring after 21 quiet days), wired into `tv.py` ticker + snapshot, `/api/arcs`, `cli arcs`, and Active Town Storylines cards at the top of the Feed tab.
- **Verification:** **284/284 unit tests pass** (`pytest -q`); **180-day soak** (`data/soak-v053.db` from `backups/miniville-t026112.db`) holds **11/11 invariants** (`+0.1%/y` total money, 0 municipal deficits, 8.3% unemployment, 0 venues below half staff, 0.2% miserable/hungry, 351 events/day, 21 active/repaid Credit Union loans, blizzard/snow/fog weather, Gen-2 dynasties, multi-kind story arcs); Patchright live UI verified with **0 console errors**.


Status updates (Tue, 22 Dec 2026, agent): **Shipped 10 new village life modules, TV/UI integration, unified digest, and full tests (`v0.71–v0.86`) on `autodev`.**

- **v0.71 (`tabletop.py`)**: Town Chess & Tabletop League (`tabletop_ratings` Elo `K=24`, `tabletop_matches`), conserved `$3` friendly stakes and purse-gated `$25` monthly tournaments (`town_account >= $5,000`).
- **v0.72 (`marina.py`)**: Lakeshore Anglers' Club & Sailboat Regattas (`marina_events`), weather-coupled `weather_hold`, conserved `$2` dock fees & half-pot winner prizes.
- **v0.73 (`botany.py`)**: Botanical Conservatory & Town Apiary (`botany_events`), seasonal blooms, storm `frost_cover`, conserved `$9` honey / `$6` beeswax sales.
- **v0.74 (`postcards.py`)**: Town Darkroom & Postcard Press (`postcards`), conserved `$5` print sales and Gazette photo-desk features on dramatic weather.
- **v0.75 (`tv.py`, `ui/server.py`)**: Wired `tabletop`, `marina`, `botany`, and `postcards` into `/api/status`, `/api/tv`, and the broadcast ticker.
- **v0.76 (`ceramics.py`)**: Pottery Kiln & Town Ceramics Studio (`kiln_firings`), 14% `kiln_crack` risk, conserved `$14` stoneware sales.
- **v0.77 (`birding.py`)**: Audubon Birding Circle & Migration Almanac (`birding_walks`), rare sightings (`MAJOR`), storm indoor slide talks, conserved `$2` guide tips.
- **v0.78 (`quilt.py`)**: Community Quilt Bee & Heirloom Patchwork Guild (`quilt_bees`), conserved `$4` fabric-kitty contributions.
- **v0.79 (`tv.py`, `ui/server.py`)**: Wired `ceramics`, `birding`, and `quilt` into `/api/status`, `/api/tv`, and the broadcast ticker.
- **v0.80 (`cinema.py`)**: Classic Film Society & Outdoor Movie Nights (`film_screenings`), weather-coupled outdoor/indoor mode, conserved `$3` concessions.
- **v0.81 (`fermentation.py`)**: Cider Press, Pickling & Fermentation Cellar (`cellar_batches`), seasonal batches with conserved `$8` direct sales.
- **v0.82 (`lanterns.py`)**: River Lantern Vigil & Seasonal Solstice Walk (`lantern_vigils`), equinox/solstice walks with conserved `$2` craft supply fees.
- **v0.83 (`tv.py`, `ui/server.py`)**: Wired `cinema`, `fermentation`, and `lanterns` into `/api/status`, `/api/tv`, and the broadcast ticker.
- **v0.84 (`tests/test_v071_v082_integration.py`)**: End-to-end money conservation, `/api/*`, and `/api/tv` snapshot smoke test across all 10 new modules.
- **v0.85 (`cli.py`, `ui/server.py`)**: Added unified `cli community-life` and `GET /api/community-life` digest.
- **Verification**: **377 passed, 0 failed** (`pytest -q`).

Open items:

1. Avatar pipeline: 129 deferred female residents awaiting IMDb StarMeter expansion
   when operator approves batch.
2. Observer UI: sigma.js bond graph (district overlay done in v0.14).
3. Scale test: 2k-5k agents (initial indexing/benchmarking done in bench5k.db).
4. The council's next election is Day 1100 — the press has not yet been tested
   on an election (endorsements are not modelled; the line only moves opinion).
5. Advance the live world on the merged v0.43 code (once the v043 soak passes):
   it migrates on first connect and the 24 new modules start living.
6. Routine: read this file → `run` the next day(s) → `digest` → write a
   `narrate-write` entry → update this file → ledger.

## v0.87–v1.02 Milestone — 20 Conserved Community Clubs & Unified Calendar
- **10 new community clubs added (20 total across v0.71–v1.00)**: `baking` (v0.87), `bandstand` (v0.88), `repair_cafe` (v0.89), `bookbindery` (v0.91), `ice_rink` (v0.92), `seed_library` (v0.93), `kite_club` (v0.95), `vinyl_swap` (v0.96), `stargazing` (v0.97), and `trivia_night` (v0.99).
- **TV Director, Status & Community Life**: All 20 clubs wired into `tv.py` (snapshots + broadcast ticker), `/api/status`, `/api/community-life`, and `cli community-life` (v0.90, v0.94, v0.98, v1.00).
- **Unified Community Calendar (v1.01)**: Added `src/miniville/community_calendar.py`, `GET /api/community-calendar?limit=&club=`, and `cli community-calendar`.
- **Verification**: All transfers strictly conserve `SUM(agent_state.money_cents) + town_account.balance_cents`. Full suite: **388 passed, 2 warnings in 11.94s** (pre-existing `anyio`/`starlette` deprecation warnings).
