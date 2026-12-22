"""Unified Community Calendar across all 20 village clubs (v1.01).

Aggregates the recent events from every community club added in v0.71-v1.00
into a single reverse-chronological timeline, filterable by ``club`` and
capped by ``limit``.
"""
from __future__ import annotations

import importlib
import sqlite3
from typing import Any

CLUB_REGISTRY: tuple[tuple[str, str, str, str], ...] = (
    ("tabletop", "Chess & Tabletop League", "list_matches", "♟️"),
    ("marina", "Lakeshore Marina Club", "list_events", "⛵"),
    ("botany", "Botanical Conservatory & Apiary", "list_events", "🌿"),
    ("postcards", "Darkroom & Postcard Press", "list_postcards", "📷"),
    ("ceramics", "Pottery Kiln & Ceramics", "list_firings", "🏺"),
    ("birding", "Birding Circle", "list_walks", "🦜"),
    ("quilt", "Community Quilt Bee", "list_bees", "🧵"),
    ("cinema", "Classic Film Society", "list_screenings", "🎬"),
    ("fermentation", "Cider & Fermentation Cellar", "list_batches", "🫙"),
    ("lanterns", "River Lantern Vigil", "list_vigils", "🏮"),
    ("baking", "Sourdough Bakery Co-op", "list_swaps", "🥖"),
    ("bandstand", "Brass Bandstand Concerts", "list_concerts", "🎺"),
    ("repair_cafe", "Fix-It Repair Cafe", "list_sessions", "🔧"),
    ("bookbindery", "Bookbindery & Zine Press", "list_editions", "📚"),
    ("ice_rink", "Pond Skate & Roller Social", "list_sessions", "⛸️"),
    ("seed_library", "Heirloom Seed Library", "list_swaps", "🌱"),
    ("kite_club", "Meadow Kite Flyers", "list_meets", "🪁"),
    ("vinyl_swap", "Vinyl Record Swap", "list_swaps", "💿"),
    ("stargazing", "Rooftop Stargazing", "list_nights", "🔭"),
    ("trivia_night", "Town Trivia Night", "list_nights", "🧠"),
)


def list_club_names() -> list[str]:
    """Return the canonical list of all 20 community club keys."""
    return [slug for slug, _, _, _ in CLUB_REGISTRY]


def unified_timeline(
    conn: sqlite3.Connection,
    limit: int = 40,
    club: str | None = None,
) -> dict[str, Any]:
    """Return a reverse-chronological feed across all (or one) community clubs."""
    target = club.strip().lower() if club else None
    per_club_limit = max(limit, 20)
    entries: list[dict[str, Any]] = []
    club_counts: dict[str, int] = {}

    for slug, label, list_fn_name, icon in CLUB_REGISTRY:
        if target and slug != target:
            continue
        mod = importlib.import_module(f".{slug}", package=__package__)
        fn = getattr(mod, list_fn_name)
        try:
            rows = fn(conn, limit=per_club_limit)
        except Exception:
            rows = []
        club_counts[slug] = len(rows)
        for row in rows:
            entries.append({
                "club": slug,
                "label": label,
                "icon": icon,
                "day": int(row.get("day", 0)),
                "season": str(row.get("season", "")),
                "year": int(row.get("year", 0)),
                "place_name": str(row.get("place_name") or ""),
                "summary": str(row.get("summary") or f"{label} event"),
            })

    entries.sort(key=lambda e: (e["day"], e["club"]), reverse=True)
    return {
        "total_clubs": len(CLUB_REGISTRY),
        "filter_club": target,
        "count": min(len(entries), limit),
        "club_counts": club_counts,
        "events": entries[:limit],
    }
