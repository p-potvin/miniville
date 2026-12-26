# Miniville Relational Systems Architecture

## Low-RAM Relational Systems Milestone (`v1.03–v1.29`)
- **Constraints:** SQLite-first indexed tables, bounded `LIMIT` queries, zero full in-memory adjacency graphs, zero heavy ML/numpy/networkx dependencies, strict money conservation (`SUM(agent_state.money_cents) + town_account.balance_cents` unchanged).
- **Modules:** `social_graph.py`, `trust_ledger.py`, `coalitions.py`, `gossip.py`, `reconciliation.py` (incl. cross-clique peace summits), `household_ties.py`, `reputation_bridge.py`, `neighbor_aid.py` (conserved $10 micro-aid), `relation_alerts.py`, `relation_prune.py`, `clique_rivalry.py`, `trust_profile.py`, `relation_health.py`, `trust_history.py`, and `relation_export.py`.
- **Trust hooks wired into:** `favors.py`, `conflict.py`, `mentorship.py`, and `encounters.py`.
- **Visibility:** Wired into `engine.py`, `tv.py`, `ui/server.py`, and `cli.py`.
- **Verification:** `409 passed, 2 warnings` (including `tests/test_relations_pipeline_e2e.py`).
