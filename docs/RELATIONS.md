# Miniville Relational Systems Architecture

## Milestone `v1.03–v2.86` (216 Cumulative Commits on `autodev`)
- **Design constraints:** SQLite-first indexed tables, bounded `LIMIT` queries, zero full in-memory adjacency graphs, zero heavy ML/numpy/networkx dependencies, strict money conservation (`SUM(agent_state.money_cents) + town_account.balance_cents` unchanged).
- **Dynamics & social memory:** `social_graph.py`, `trust_ledger.py`, `coalitions.py`, `gossip.py`, `gossip_retraction.py`, `gossip_cooling.py`, `gossip_pulse.py`, `reconciliation.py`, `grudge_forgiveness.py`, `trust_decay.py`, `trust_milestones.py`, `household_ties.py`, `household_gifts.py`, `household_solidarity.py`, `household_mediation.py`, `household_visitors.py`, `neighbor_checkins.py`, `reputation_bridge.py`, `neighbor_aid.py`, `clique_events.py`, `clique_defection.py`, `clique_welcome.py`, `clique_rivalry.py`, `clique_cooperation.py`, `clique_mediation.py`, `clique_morale.py`, `social_brokers.py`, and `welcome_wagon.py`.
- **Observability, hygiene & diagnostics:** `relation_alerts.py`, `relation_prune.py`, `relation_cleanup.py`, `relation_snapshot_prune.py`, `relation_indexes.py`, `relation_health.py`, `relation_trends.py`, `trust_history.py`, `trust_profile.py`, `trust_reciprocity.py`, `social_influence.py`, `relation_digest.py`, `relation_export.py`, `relation_audit.py`, `relation_benchmark.py`, and `relation_doctor.py`.
- **Trust hooks wired into:** `favors.py`, `conflict.py`, `mentorship.py`, and `encounters.py`, `potlucks.py`, `correspondence.py`, and `courts.py`, `banking.py`, `crime.py`, and `book_club.py`, `guilds.py`, `flea_market.py`, `commons_library.py`, and `competitions.py`, `neighborhood.py`, `health.py`, and `keepsakes.py`, `sports.py`, `theater.py`, and `pets.py`, `culture.py`, `harvest.py`, and `radio.py`, `politics.py`, `renovations.py`, and `youth.py`, `individual.py`, `jobs.py`, and `milestones.py` (100% of relationship upserts).
- **Visibility:** Integrated into `engine.py`, `tv.py`, `ui/server.py`, and `cli.py`.


## Trust Reasons Breakdown (`v2.07–v2.10`)

- `trust_reasons.top_trust_reasons(conn, limit=20)` — bounded SQLite `GROUP BY reason` breakdown.
- `GET /api/relations/reasons?limit=20` — HTTP endpoint.
- `miniville relation-reasons --limit 15` — CLI table view.


## Trust Leaderboard (`v2.11–v2.14`)

- `trust_leaderboard.trust_leaderboard(conn, limit=10)` — bounded SQLite ranking of living residents by incoming trust & grudge.
- `GET /api/relations/leaderboard?limit=10` — HTTP endpoint.
- `miniville relation-leaderboard --limit 10` — CLI table view.


## Mutual Dyads (`v2.15–v2.18`)

- `trust_dyads.top_mutual_dyads(conn, limit=10)` — bounded SQLite self-join finding strongest mutual bonds & hottest rivalries.
- `GET /api/relations/dyads?limit=10` — HTTP endpoint.
- `miniville relation-dyads --limit 10` — CLI table view.


## Recent Trust Changes (`v2.19–v2.22`)

- `trust_recent.recent_trust_changes(conn, limit=20, min_day=0)` — bounded SQLite query for latest directed trust changes.
- `GET /api/relations/recent?limit=20&min_day=0` — HTTP endpoint.
- `miniville relation-recent --limit 15 --min-day 0` — CLI table view.


## Active Grudges Watch (`v2.23–v2.26`)

- `grudge_watch.active_grudges(conn, limit=15, min_grudge=10.0)` — bounded SQLite hotspot query flagging mutual feuds.
- `GET /api/relations/grudges?limit=15&min_grudge=10` — HTTP endpoint.
- `miniville relation-grudges --limit 15 --min-grudge 10` — CLI table view.


## Pairwise Trust Lookup (`v2.27–v2.30`)

- `trust_pair.inspect_pair(conn, a_id, b_id)` — O(1) indexed SQLite bidirectional trust & relationship lookup.
- `GET /api/relations/pair?a_id=1&b_id=2` — HTTP endpoint.
- `miniville relation-pair <a_id> <b_id>` — CLI detail view.


## Reliability Rankings (`v2.31–v2.34`)

- `trust_reliability.reliability_rankings(conn, limit=10)` — bounded SQLite ranking of living residents by incoming reliability.
- `GET /api/relations/reliability?limit=10` — HTTP endpoint.
- `miniville relation-reliability --limit 10` — CLI table view.


## Trust Distribution Histogram (`v2.35–v2.38`)

- `trust_distribution.trust_histogram(conn)` — single-pass SQLite 5-bucket trust histogram (`hostile`, `wary`, `neutral`, `trusted`, `devoted`).
- `GET /api/relations/distribution` — HTTP endpoint.
- `miniville relation-distribution` — CLI ASCII histogram.


## Asymmetric Trust Radar (`v2.39–v2.42`)

- `trust_asymmetry.asymmetric_pairs(conn, limit=15, min_gap=15.0)` — bounded SQLite self-join flagging lopsided trust pairs.
- `GET /api/relations/asymmetry?limit=15&min_gap=15` — HTTP endpoint.
- `miniville relation-asymmetry --limit 15 --min-gap 15` — CLI table view.


## Social Reach Ranking (`v2.43–v2.46`)

- `trust_reach.social_reach(conn, limit=10, min_trust=60.0)` — bounded SQLite ranking of living residents by high-trust ally count and rivals.
- `GET /api/relations/reach?limit=10&min_trust=60` — HTTP endpoint.
- `miniville relation-reach --limit 10 --min-trust 60` — CLI table view.


## Town Cohesion Pulse (`v2.47–v2.50`)

- `trust_cohesion.town_cohesion(conn)` — single-pass SQLite social health pulse (`0–100`).
- `GET /api/relations/cohesion` — HTTP endpoint.
- `miniville relation-cohesion` — CLI summary.


## Trust Polarity (`v2.51–v2.54`)

- `trust_polarity.polarizing_residents(conn, limit=10, min_raters=2)` — bounded SQLite ranking by incoming trust spread (`MAX - MIN`).
- `GET /api/relations/polarity?limit=10&min_raters=2` — HTTP endpoint.
- `miniville relation-polarity --limit 10 --min-raters 2` — CLI table view.


## Peacemaker / Mediator Finder (`v2.55–v2.58`)

- `trust_mediators.find_mediators(conn, a_id, b_id, limit=5, min_trust=60.0)` — bounded SQLite query finding mutually trusted living peacemakers.
- `GET /api/relations/mediators?a_id=1&b_id=2&limit=5&min_trust=60` — HTTP endpoint.
- `miniville relation-mediators <a_id> <b_id> --limit 5 --min-trust 60` — CLI view.


## Shared-Rival Coalitions (`v2.59–v2.62`)

- `trust_coalitions.shared_rival_coalitions(conn, limit=10, min_grudge=10.0)` — bounded SQLite self-join detecting pairs sharing a common rival.
- `GET /api/relations/coalitions?limit=10&min_grudge=10` — HTTP endpoint.
- `miniville relation-coalitions --limit 10 --min-grudge 10` — CLI view.


## Dormant Ties Detector (`v2.63–v2.66`)

- `trust_dormant.dormant_ties(conn, current_day=None, min_age_days=14, limit=15)` — bounded SQLite query finding long-idle trust ties ready for rekindling.
- `GET /api/relations/dormant?limit=15&min_age_days=14` — HTTP endpoint.
- `miniville relation-dormant --limit 15 --min-age-days 14` — CLI view.


## Unified Relations Brief (`v2.67–v2.70`, 216 Cumulative Commits)

- `trust_brief.relations_brief(conn, limit=5)` — unified SQLite briefing combining cohesion, distribution, coalitions, polarity, and dormant ties.
- `GET /api/relations/brief?limit=5` — HTTP endpoint.
- `miniville relation-brief --limit 5` — CLI executive summary.


## Feud Hotspots (`v2.71–v2.74`)

- `trust_hotspots.feud_hotspots(conn, limit=15, min_grudge=10.0)` — bounded SQLite conflict pressure & mutual-feud detector.
- `GET /api/relations/hotspots?limit=15&min_grudge=10` — HTTP endpoint.
- `miniville relation-hotspots --limit 15 --min-grudge 10` — CLI view.


## Mutual Trusted Bonds (`v2.75–v2.78`)

- `trust_bonds.mutual_bonds(conn, limit=15, min_trust=65.0, max_grudge=5.0)` — bounded SQLite reciprocal-ally finder.
- `GET /api/relations/bonds?limit=15&min_trust=65&max_grudge=5` — HTTP endpoint.
- `miniville relation-bonds --limit 15 --min-trust 65 --max-grudge 5` — CLI view.


## Fragile Ties (`v2.79–v2.82`)

- `trust_fragile.fragile_ties(conn, limit=15, min_trust=60.0, max_reliability=45.0)` — bounded SQLite query finding high-trust yet unreliable ties.
- `GET /api/relations/fragile?limit=15&min_trust=60&max_reliability=45` — HTTP endpoint.
- `miniville relation-fragile --limit 15 --min-trust 60 --max-reliability 45` — CLI view.


## Socially Isolated Residents (`v2.83–v2.86`)

- `trust_isolated.isolated_residents(conn, limit=15, min_trust=55.0)` — bounded SQLite query ranking living residents with the fewest incoming trusted allies (including 0).
- `GET /api/relations/isolated?limit=15&min_trust=55` — HTTP endpoint.
- `miniville relation-isolated --limit 15 --min-trust 55` — CLI view.

## Civic Guarantees & Cross-Module Trust Actions (v2.87–v2.90)

`src/miniville/civic_guarantees.py` wires existing relational detectors directly into core simulation systems on each daily tick (`engine.py`):

- **Loan Cosigning (`loans` + `agent_state` + `trust_scores` + `agents.standing`)**: Living adults with high trust (`>= 65.0`) and reliability (`>= 55.0`) toward a borrower with missed payments pay a strictly conserved bridge installment (`guarantor -> lender`), reducing `missed_weeks`, warming `relationships`, and earning `+1` bounded standing (14-day cooldown, max 2/day).
- **Mediator Peace Bonds (`trust_hotspots` + `trust_mediators` + `reconciliation_truces` + `town_account`)**: Mutually trusted mediators (`>= 60.0`) post a conserved `$50.00` good-faith peace bond into the town purse (`mediator -> town_account`) to cool escalating feuds (`grudge >= 15.0`), slashing grudge by `12.0` on both sides and recording a truce (14-day cooldown, max 2/day).
- **Fragile-Tie Strain (`trust_fragile`)**: High-trust / low-reliability ties take mild confidence erosion (`trust -2.0`, `grudge +1.5`) so guarantees stay grounded in reliability (14-day cooldown, max 2/day).
- **API & CLI**: `GET /api/civic/guarantees?limit=20&kind=...` and `miniville civic-guarantees [--limit N] [--kind ...]` expose aggregate counts, backed totals, and recent actions.
