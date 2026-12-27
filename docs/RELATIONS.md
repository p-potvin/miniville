# Miniville Relational Systems Architecture

## Milestone `v1.03–v1.70` (100 Cumulative Commits on `autodev`)
- **Design constraints:** SQLite-first indexed tables, bounded `LIMIT` queries, zero full in-memory adjacency graphs, zero heavy ML/numpy/networkx dependencies, strict money conservation (`SUM(agent_state.money_cents) + town_account.balance_cents` unchanged).
- **Dynamics & social memory:** `social_graph.py`, `trust_ledger.py`, `coalitions.py`, `gossip.py`, `gossip_retraction.py`, `gossip_cooling.py`, `gossip_pulse.py`, `reconciliation.py`, `grudge_forgiveness.py`, `trust_decay.py`, `trust_milestones.py`, `household_ties.py`, `household_gifts.py`, `household_solidarity.py`, `household_mediation.py`, `household_visitors.py`, `neighbor_checkins.py`, `reputation_bridge.py`, `neighbor_aid.py`, `clique_events.py`, `clique_defection.py`, `clique_welcome.py`, `clique_rivalry.py`, `clique_cooperation.py`, `clique_mediation.py`, `clique_morale.py`, `social_brokers.py`, and `welcome_wagon.py`.
- **Observability, hygiene & diagnostics:** `relation_alerts.py`, `relation_prune.py`, `relation_cleanup.py`, `relation_snapshot_prune.py`, `relation_indexes.py`, `relation_health.py`, `relation_trends.py`, `trust_history.py`, `trust_profile.py`, `trust_reciprocity.py`, `social_influence.py`, `relation_digest.py`, `relation_export.py`, `relation_audit.py`, `relation_benchmark.py`, and `relation_doctor.py`.
- **Trust hooks wired into:** `favors.py`, `conflict.py`, `mentorship.py`, and `encounters.py`.
- **Visibility:** Integrated into `engine.py`, `tv.py`, `ui/server.py`, and `cli.py`.
