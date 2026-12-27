# Miniville Relational Systems Architecture

## Milestone `v1.03–v1.50`
- **Design constraints:** SQLite-first indexed tables, bounded `LIMIT` queries, zero full in-memory adjacency graphs, zero heavy ML/numpy/networkx dependencies, strict money conservation (`SUM(agent_state.money_cents) + town_account.balance_cents` unchanged).
- **Core & dynamics:** `social_graph.py`, `trust_ledger.py`, `coalitions.py`, `gossip.py`, `gossip_retraction.py`, `reconciliation.py` (mediated truces, cross-clique peace summits, direct apologies), `grudge_forgiveness.py`, `household_ties.py`, `household_gifts.py` (conserved $5 gifts), `household_solidarity.py`, `neighbor_checkins.py`, `reputation_bridge.py`, `neighbor_aid.py` (conserved $10 micro-aid), `clique_events.py`, `clique_defection.py`, `clique_rivalry.py`, `clique_cooperation.py`, and `welcome_wagon.py`.
- **Observability, hygiene & safety:** `relation_alerts.py`, `relation_prune.py`, `relation_indexes.py`, `relation_health.py`, `trust_history.py`, `trust_profile.py`, `trust_reciprocity.py`, `social_influence.py`, `relation_digest.py`, `relation_export.py`, and `relation_audit.py`.
- **Trust hooks wired into:** `favors.py`, `conflict.py`, `mentorship.py`, and `encounters.py`.
- **Visibility:** Integrated into `engine.py`, `tv.py`, `ui/server.py`, and `cli.py`.
