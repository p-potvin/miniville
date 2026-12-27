"""Tests for trust_ledger wiring in workplace promotions (v2.04)."""
from __future__ import annotations

from miniville import db as dbmod, jobs


def test_jobs_exposes_trust_ledger_hook(tmp_path):
    assert hasattr(jobs, "trust_ledger")
    p = tmp_path / "job_t.db"
    c = dbmod.connect(p)
    assert c.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='trust_scores'").fetchone()
    c.close()
