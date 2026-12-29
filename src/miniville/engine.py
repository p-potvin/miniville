"""The world tick loop."""
from __future__ import annotations

import sqlite3

from . import (
    ambitions,
    arcs,
    awards,
    banking,
    baking,
    bandstand,
    repair_cafe,
    bookbindery,
    ice_rink,
    seed_library,
    kite_club,
    vinyl_swap,
    stargazing,
    trivia_night,
    social_graph,
    trust_ledger,
    coalitions,
    gossip,
    civic_guarantees,
    civic_resilience,
    hardship_events,
    outside_world,
    reconciliation,
    household_ties,
    reputation_bridge,
    neighbor_aid,
    clique_rivalry,
    relation_prune,
    trust_history,
    clique_events,
    clique_defection,
    household_gifts,
    relation_indexes,
    welcome_wagon,
    grudge_forgiveness,
    neighbor_checkins,
    gossip_retraction,
    clique_cooperation,
    clique_welcome,
    trust_decay,
    relation_cleanup,
    household_mediation,
    gossip_cooling,
    relation_snapshot_prune,
    trust_milestones,
    clique_mediation,
    trust_recovery_boost,
    birding,
    botany,
    ceramics,
    chapters,
    chronicle,
    conflict,
    courts,
    crime,
    cuisine,
    economy,
    enterprise,
    events,
    expansion,
    fermentation,
    festivals,
    groups,
    growth,
    book_club,
    commons_library,
    fire_brigade,
    genealogy,
    plaques,
    sabbaticals,
    theater,
    flea_market,
    guilds,
    jubilee,
    renovations,
    harvest,
    health,
    history,
    pets,
    radio,
    sports,
    youth,
    cinema,
    civic_projects,
    competitions,
    correspondence,
    culture,
    individual,
    keepsakes,
    mentorship,
    milestones,
    neighborhood,
    jobs,
    marina,
    lanterns,
    market,
    memory,
    museum,
    music,
    observatory,
    politics,
    postcards,
    potlucks,
    press,
    quilt,
    real_estate,
    regional,
    relief,
    tabletop,
    reputation,
    mortality,
    newspaper,
    seasons,
    shocks,
    transit,
    utilities,
    weather,
)
from .db import get_meta, set_meta
from .deviations import apply_deviations
from .encounters import run_encounters
from .events import MINOR, emit
from .favors import spouse_discovery
from .life import apply_conditions, daily_life_lottery
from .needs import apply_all_needs, apply_needs
from .rng import rng_for
from .schedules import rebuild_day_plans
from .timekeeper import TICKS_PER_DAY, day_of, tick_of_day

# occasional town-level happenings
TOWN_EVENTS = [
    ("town", "The Miniville Gazette publishes its weekly edition."),
    ("town", "A farmers' market sets up in the Community Center lot."),
    ("town", "The high school team wins a home game; Greenhill celebrates."),
    ("town", "A pipe bursts downtown; Town Hall crews scramble."),
]


def _move_agents(conn: sqlite3.Connection, tick: int) -> int:
    tod = tick_of_day(tick)
    cur = conn.execute(
        """UPDATE agent_state SET place_id = (
               SELECT place_id FROM plans
               WHERE plans.agent_id=agent_state.agent_id AND plans.tick=?),
               activity = (
               SELECT activity FROM plans
               WHERE plans.agent_id=agent_state.agent_id AND plans.tick=?)
           WHERE EXISTS (SELECT 1 FROM plans
               WHERE plans.agent_id=agent_state.agent_id AND plans.tick=?)""",
        (tod, tod, tod))
    return cur.rowcount


def _ambient_town_event(conn: sqlite3.Connection, tick: int, seed: str) -> None:
    r = rng_for(seed, "town", tick)
    if r.random() < 0.012:
        individual.grounded_town_event(conn, tick, seed, r)


def _pay_and_spend(conn: sqlite3.Connection, tick: int) -> dict:
    """Wages out of the businesses, household spending back into them."""
    paid = economy.pay_wages(conn, tick)
    spent = economy.charge_spending(conn, tick)
    return {"wages": paid, **spent}


def _day_start(conn: sqlite3.Connection, tick: int, seed: str) -> dict:
    """Settle yesterday's books, age the town, then build today."""
    stats: dict = {"birthdays": seasons.birthdays(conn, tick, seed)}
    genealogy.backfill_lineage(conn)
    individual.ensure_profiles(conn, seed)

    economy.ensure_businesses(conn)
    economy.record_day(conn, tick)
    stats["businesses"] = economy.settle_businesses(conn, tick, seed)
    stats["pensions"] = economy.pay_pensions(conn, tick)
    stats["rent"] = economy.collect_rent(conn, tick, seed)
    stats["levy"] = economy.weekly_levy(conn, tick, seed)
    stats["labour"] = economy.wage_dynamics(conn, tick, seed)
    stats["enterprise"] = enterprise.due(conn, tick, seed)
    stats["banking"] = banking.due(conn, tick, seed)
    stats["shocks"] = shocks.apply_due(conn, tick, seed)
    stats["retirements"] = len(jobs.retirements(conn, tick, seed))
    if day_of(tick) % 7 == 0:
        stats["turnover"] = jobs.turnover(conn, tick, seed)
        stats["hiring"] = jobs.hiring_pass(conn, tick, seed)["hired"]
        stats["careers"] = jobs.careers(conn, tick, seed)
        stats["groups"] = groups.refresh_standing(conn)
        # public opinion moves weekly, before any motion reads it: the town's
        # own conditions and the Gazette's reach pull it in different directions
        stats["opinion"] = press.update(conn, tick)

    stats["weather"] = weather.due(conn, tick, seed)
    stats["market"] = market.daily_market(conn, day_of(tick), seed)
    stats["festivals"] = festivals.due(conn, tick, seed)
    stats["museum"] = museum.daily_museum(conn, day_of(tick), seed)
    stats["transit"] = transit.daily_transit(conn, day_of(tick), seed)
    stats["awards"] = awards.daily_awards(conn, day_of(tick), seed)
    stats["potlucks"] = potlucks.daily_potlucks(conn, day_of(tick), seed)
    stats["expansion"] = expansion.daily_expansion(conn, day_of(tick), seed)
    stats["regional"] = regional.daily_regional(conn, day_of(tick), seed)
    stats["real_estate"] = real_estate.daily_real_estate(conn, day_of(tick), seed)
    stats["courts"] = courts.daily_courts(conn, day_of(tick), seed)
    stats["chapters"] = chapters.daily_chapters(conn, day_of(tick), seed)
    stats["utilities"] = utilities.daily_utilities(conn, day_of(tick), seed)
    stats["observatory"] = observatory.daily_observatory(conn, day_of(tick), seed)
    stats["cuisine"] = cuisine.daily_cuisine(conn, day_of(tick), seed)
    stats["music"] = music.daily_music(conn, day_of(tick), seed)
    stats["relief"] = relief.daily_relief(conn, day_of(tick), seed)
    stats["tabletop"] = tabletop.daily_tabletop(conn, day_of(tick), seed)
    stats["marina"] = marina.daily_marina(conn, day_of(tick), seed)
    stats["botany"] = botany.daily_botany(conn, day_of(tick), seed)
    stats["postcards"] = postcards.daily_postcards(conn, day_of(tick), seed)
    stats["ceramics"] = ceramics.daily_ceramics(conn, day_of(tick), seed)
    stats["birding"] = birding.daily_birding(conn, day_of(tick), seed)
    stats["quilt"] = quilt.daily_quilt(conn, day_of(tick), seed)
    stats["cinema"] = cinema.daily_cinema(conn, day_of(tick), seed)
    stats["fermentation"] = fermentation.daily_fermentation(conn, day_of(tick), seed)
    stats["lanterns"] = lanterns.daily_lanterns(conn, day_of(tick), seed)
    stats["baking"] = baking.daily_baking(conn, day_of(tick), seed)
    stats["bandstand"] = bandstand.daily_bandstand(conn, day_of(tick), seed)
    stats["repair_cafe"] = repair_cafe.daily_repair_cafe(conn, day_of(tick), seed)
    stats["bookbindery"] = bookbindery.daily_bookbindery(conn, day_of(tick), seed)
    stats["ice_rink"] = ice_rink.daily_ice_rink(conn, day_of(tick), seed)
    stats["seed_library"] = seed_library.daily_seed_library(conn, day_of(tick), seed)
    stats["kite_club"] = kite_club.daily_kite_club(conn, day_of(tick), seed)
    stats["vinyl_swap"] = vinyl_swap.daily_vinyl_swap(conn, day_of(tick), seed)
    stats["stargazing"] = stargazing.daily_stargazing(conn, day_of(tick), seed)
    stats["trivia_night"] = trivia_night.daily_trivia_night(conn, day_of(tick), seed)
    stats["social_graph"] = social_graph.daily_introductions(conn, day_of(tick), seed)
    stats["trust_ledger"] = trust_ledger.daily_trust_sync(conn, day_of(tick), seed)
    stats["coalitions"] = coalitions.recompute_coalitions(conn, day_of(tick), seed)
    stats["gossip"] = gossip.daily_gossip_ripple(conn, day_of(tick), seed)
    stats["reconciliation"] = reconciliation.daily_reconciliations(conn, day_of(tick), seed)
    stats["civic_guarantees"] = civic_guarantees.daily_civic_guarantees(conn, day_of(tick), tick, seed)
    stats["outside_world"] = outside_world.daily_outside_pulse(conn, day_of(tick), tick, seed)
    stats["civic_resilience"] = civic_resilience.daily_resilience_tick(conn, day_of(tick), tick, seed)
    stats["hardship_events"] = hardship_events.daily_hardship_events(conn, day_of(tick), tick, seed)
    stats["household_alliances"] = household_ties.recompute_alliances(conn, day_of(tick), seed)
    stats["reputation_bridge"] = reputation_bridge.daily_reputation_sync(conn, day_of(tick), seed)
    stats["mutual_aid"] = neighbor_aid.daily_mutual_aid(conn, day_of(tick), seed)
    stats["clique_rivalries"] = clique_rivalry.recompute_clique_rivalries(conn, day_of(tick), seed)
    stats["relation_prune"] = relation_prune.prune_relations(conn, day_of(tick))
    stats["clique_summit"] = reconciliation.maybe_cross_clique_summit(conn, day_of(tick))
    stats["direct_apologies"] = reconciliation.daily_direct_apologies(conn, day_of(tick))
    relation_indexes.ensure_relation_indexes(conn)
    stats["clique_gathering"] = clique_events.daily_clique_gathering(conn, day_of(tick), seed)
    stats["clique_exits"] = clique_defection.daily_clique_exits(conn, day_of(tick))
    stats["household_gifts"] = household_gifts.maybe_exchange_alliance_gifts(conn, day_of(tick))
    stats["welcome_wagon"] = welcome_wagon.daily_welcome_wagon(conn, day_of(tick))
    stats["quiet_forgiveness"] = grudge_forgiveness.daily_quiet_forgiveness(conn, day_of(tick))
    stats["neighbor_checkins"] = neighbor_checkins.daily_neighbor_checkins(conn, day_of(tick))
    stats["rumor_pushbacks"] = gossip_retraction.daily_rumor_pushback(conn, day_of(tick))
    stats["clique_cooperation"] = clique_cooperation.maybe_clique_cooperation(conn, day_of(tick))
    stats["clique_inductions"] = clique_welcome.daily_clique_inductions(conn, day_of(tick))
    stats["trust_drift"] = trust_decay.daily_trust_drift(conn, day_of(tick))
    stats["clique_cleanup"] = relation_cleanup.daily_deceased_clique_cleanup(conn)
    stats["household_mediation"] = household_mediation.daily_household_mediation(conn, day_of(tick))
    stats["gossip_pruned"] = gossip_cooling.prune_stale_gossip(conn, day_of(tick))
    stats["snapshots_pruned"] = relation_snapshot_prune.prune_old_snapshots(conn)
    stats["bond_milestones"] = trust_milestones.daily_bond_milestones(conn, day_of(tick))
    stats["broker_mediation"] = clique_mediation.daily_broker_mediation(conn, day_of(tick))
    stats["mutual_friend_cooling"] = trust_recovery_boost.daily_mutual_friend_cooling(conn, day_of(tick))
    stats["social_health"] = trust_history.record_daily_snapshot(conn, day_of(tick))
    stats["plans"] = rebuild_day_plans(conn, day_of(tick), seed)
    seasons.announce_day(conn, tick)
    stats["life_events"] = daily_life_lottery(conn, tick, seed)
    stats["individual"] = individual.daily_happenings(conn, tick, seed)
    stats["mentorship"] = mentorship.due(conn, tick, seed)
    stats["keepsakes"] = keepsakes.due(conn, tick, seed)
    stats["culture"] = culture.due(conn, tick, seed)
    stats["neighborhood"] = neighborhood.due(conn, tick, seed)
    stats["health"] = health.due(conn, tick, seed)
    stats["pets"] = pets.due(conn, tick, seed)
    stats["flea_market"] = flea_market.due(conn, tick, seed)
    stats["youth"] = youth.due(conn, tick, seed)
    stats["radio"] = radio.due(conn, tick, seed)
    stats["guilds"] = guilds.due(conn, tick, seed)
    stats["harvest"] = harvest.due(conn, tick, seed)
    stats["sports"] = sports.due(conn, tick, seed)
    stats["fire_brigade"] = fire_brigade.due(conn, tick, seed)
    stats["book_club"] = book_club.due(conn, tick, seed)
    stats["renovations"] = renovations.due(conn, tick, seed)
    stats["jubilee"] = jubilee.due(conn, tick, seed)
    stats["theater"] = theater.due(conn, tick, seed)
    stats["commons_library"] = commons_library.due(conn, tick, seed)
    stats["plaques"] = plaques.due(conn, tick, seed)
    stats["sabbaticals"] = sabbaticals.due(conn, tick, seed)
    stats["history"] = history.due(conn, tick, seed)
    stats["civic_projects"] = civic_projects.due(conn, tick, seed)
    stats["milestones"] = milestones.due(conn, tick, seed)
    stats["competitions"] = competitions.due(conn, tick, seed)
    stats["ambitions"] = ambitions.due(conn, tick, seed)
    stats["correspondence"] = correspondence.due(conn, tick, seed)
    stats["crime"] = crime.daily_crime(conn, tick, seed)
    stats["betrayals"] = spouse_discovery(conn, tick, seed)
    stats["deaths"] = mortality.daily_mortality(conn, tick, seed)
    stats["births"] = growth.births(conn, tick, seed)
    stats["standing"] = reputation.accrue(conn, tick, seed)
    decided = politics.due(conn, tick)
    if decided:
        stats["politics"] = decided
    acted = conflict.due(conn, tick, seed)
    if acted:
        stats["conflict"] = acted
    stats["arcs"] = arcs.due(conn, tick, seed)
    return stats


def step(conn: sqlite3.Connection, seed: str) -> dict:
    """Advance one tick. Returns stats."""
    tick = int(get_meta(conn, "tick", "0") or 0)
    stats = {"tick": tick}
    if tick_of_day(tick) == 0:
        stats.update(_day_start(conn, tick, seed))
    _move_agents(conn, tick)
    apply_conditions(conn, tick)              # sick agents stay home resting
    crime.apply_jail(conn)                    # ...and the jailed sit at Town Hall
    apply_deviations(conn, tick, seed)        # mood can push agents off-plan

    apply_all_needs(conn)
    stats["interactions"] = run_encounters(conn, tick, seed)
    stats["personal_events"] = individual.tick_happenings(conn, tick, seed)
    _pay_and_spend(conn, tick)
    _ambient_town_event(conn, tick, seed)

    set_meta(conn, "tick", str(tick + 1))
    conn.commit()

    if tick_of_day(tick) == TICKS_PER_DAY - 1:
        individual.update_favorite_places(conn, day_of(tick))
        text = chronicle.write_day(conn, day_of(tick), seed)
        stats["chronicle"] = len(text)
        stats["memories"] = memory.record_event_memories(conn, tick)
        if day_of(tick) % 3 == 2:
            stats["reflections"] = memory.reflect_all(conn, day_of(tick))
        if day_of(tick) % newspaper.DAYS_PER_WEEK == newspaper.DAYS_PER_WEEK - 1:
            newspaper.publish_week(conn, newspaper.week_of(day_of(tick)), seed)
    return stats


def run(conn: sqlite3.Connection, ticks: int, seed: str, verbose=False) -> None:
    day_interactions = 0
    for _ in range(ticks):
        stats = step(conn, seed)
        day_interactions += stats.get("interactions", 0)
        if verbose and stats.get("tick", 0) % 48 == 47:
            d = day_of(stats["tick"])
            print(f"  day {d+1}: {day_interactions} interactions")
            day_interactions = 0
