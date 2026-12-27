"""Tests for One-Shot Relational Diagnostics (v1.69)."""
from __future__ import annotations

from miniville import db as dbmod, relation_doctor


def test_run_relation_doctor_reports_ok_and_all_sections(tmp_path):
    p = tmp_path / "rdoc.db"
    c = dbmod.connect(p)
    res = relation_doctor.run_relation_doctor(c, apply_indexes=True)
    assert res["ok"] is True
    assert res["indexes"]["applied"] == 6
    assert "audit" in res and "benchmark" in res and "trend" in res
    c.close()
