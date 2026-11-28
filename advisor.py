"""Explainable, local heuristics. These are comparisons, not optimal-play claims."""
from __future__ import annotations

import html
import re
from collections import Counter
from dataclasses import dataclass

from cards_db import CardsDatabase
from native_zh import translate
from parser import BattlegroundsState, MinionStats


def plain_text(text: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", "", text)).replace("\n", " ")


def _name(minion: MinionStats, cards: CardsDatabase, tr=translate) -> str:
    card = cards.get(minion.card_id)
    return card.name if card else minion.name or minion.card_id or tr("Unknown minion")


def _stat_total(minion: MinionStats) -> int | None:
    if minion.attack is None or minion.health is None:
        return None
    return minion.attack + minion.health


@dataclass(frozen=True)
class ShopSuggestion:
    minion: MinionStats
    score: float
    reasons: tuple[str, ...]
    text: str
    replacement: str = ""


@dataclass(frozen=True)
class ThreatSummary:
    total_attack: int | None
    total_health: int | None
    highest_attack: int | None
    highest_health: int | None
    signals: tuple[str, ...]


def compare_shop(state: BattlegroundsState, cards: CardsDatabase, tr=translate) -> list[ShopSuggestion]:
    """Rank observed shop minions with explicitly limited, visible heuristics."""
    copies = Counter(m.card_id for m in state.board_stats + state.hand_stats)
    board_tribes = [set(card.races) for m in state.board_stats if (card := cards.get(m.card_id))]
    weakest = min((m for m in state.board_stats if _stat_total(m) is not None),
                  key=lambda minion: _stat_total(minion), default=None)
    result = []
    for minion in state.shop_stats:
        card = cards.get(minion.card_id)
        reasons = []
        score = 0.
        current_total = _stat_total(minion)
        if current_total is not None:
            score = current_total
            reasons.append(tr("{attack}/{health} current stats", attack=minion.attack, health=minion.health))
            if len(state.board_stats) >= 7 and weakest is not None:
                delta = current_total - _stat_total(weakest)
                reasons.append(tr("{delta:+g} raw stat total vs weakest logged slot (effects excluded)", delta=delta))
        else:
            reasons.append(tr("Stats incomplete; score is partial"))
        replacement = ""
        if len(state.board_stats) >= 7 and weakest is not None:
            weakest_name = _name(weakest, cards, tr)
            replacement = tr("Compare with {name} ({attack}/{health}); effects are not compared.",
                             name=weakest_name, attack=weakest.attack, health=weakest.health)
        if card:
            races = set(card.races)
            matches = sum(bool(races and other and (races & other or "ALL" in races or "ALL" in other))
                          for other in board_tribes)
            if matches:
                score += 2 * matches
                reasons.append(tr("Shares a tribe with {matches} board minions (+{bonus})", matches=matches, bonus=2 * matches))
            reasons.append(" / ".join(tr(race.replace("_", " ").title()) for race in card.minion_type.split(" / ")))
        if copies[minion.card_id]:
            reasons.append(tr("{copies} matching card IDs already on board/in hand", copies=copies[minion.card_id]))
        bonuses = {"DIVINE_SHIELD": 3, "TAUNT": 1, "WINDFURY": 2,
                   "VENOMOUS": 3, "POISONOUS": 3, "REBORN": 2}
        for keyword in minion.keywords:
            bonus = bonuses.get(keyword, 0)
            score += bonus
            reasons.append(tr("{keyword} (+{bonus})", keyword=tr(keyword.replace("_", " ").title()), bonus=bonus))
        result.append(ShopSuggestion(minion, score, tuple(reasons),
                                     plain_text(card.text) if card else tr("Card text unavailable"), replacement))
    return sorted(result, key=lambda suggestion: (-suggestion.score, suggestion.minion.entity_id))


def economy_notes(state: BattlegroundsState, tr=translate) -> list[str]:
    """Use only costs observed in the current log; never assume a patch's economy."""
    if state.in_combat:
        return [tr("Combat: spending reminders paused.")]
    if state.gold is None:
        return [tr("Gold has not been logged yet; affordability is unknown.")]
    output = [tr("{gold} gold available · {count}/7 board slots", gold=state.gold, count=len(state.board_stats))]
    if not state.action_costs:
        output.append(tr("Waiting for logged action costs; no fixed-cost assumptions."))
    for action, cost in sorted(state.action_costs.items()):
        suffix = _spending_outcome(state.gold, cost, tr)
        output.append(tr("{action}: {cost} gold — {outcome}", action=tr(action), cost=cost, outcome=suffix))
    # Show only sequences made from actions that were actually logged this turn.
    for first, second in (("Buy", "Refresh"), ("Refresh", "Buy"), ("Buy", "Upgrade"), ("Upgrade", "Buy")):
        first_cost, second_cost = state.action_costs.get(first), state.action_costs.get(second)
        if first_cost is None or second_cost is None:
            continue
        outcome = _spending_outcome(state.gold, first_cost + second_cost, tr)
        output.append(tr("{first} → {second}: {outcome}", first=tr(first), second=tr(second), outcome=outcome))
    buy = state.action_costs.get("Buy")
    if buy and state.gold >= buy:
        output.append(tr("Budget for up to {count} buys, before other spending.", count=state.gold // buy))
    if state.gold > 0:
        output.append(tr("Remember remaining gold before ending recruit; unused gold normally does not carry over."))
    if len(state.board_stats) >= 7:
        output.append(tr("Board full: compare card effects before replacing a slot."))
    if len(state.hand_stats) >= 10:
        output.append(tr("At least 10 minions in hand; check hand space before buying."))
    output.append(tr("Affordability does not prove an action is legal (targets, hand space, or power charges)."))
    return output


def _spending_outcome(gold: int, cost: int, tr) -> str:
    if cost <= gold:
        return tr("affordable; {remaining} gold left", remaining=gold - cost)
    return tr("need {missing} more gold", missing=cost - gold)


def recruit_plan(state: BattlegroundsState, cards: CardsDatabase, tr=translate, *, shop_first=False) -> list[str]:
    """Short Recruit surface combining logged affordability and shop heuristics."""
    economy = economy_notes(state, tr)
    if state.in_combat:
        return economy
    suggestions = compare_shop(state, cards, tr)
    if not suggestions:
        shop = [tr("No shop minions observed yet; no buy recommendation.")]
    else:
        best = suggestions[0]
        shop = [tr("Heuristic shop lead: {name} · score {score:g}", name=_name(best.minion, cards, tr), score=best.score)]
        shop.extend(f"  {reason}" for reason in best.reasons[:3])
        if best.replacement:
            shop.append("  " + best.replacement)
    return shop + economy if shop_first else economy + shop


def threat_summary(board: list[MinionStats], cards: CardsDatabase, tr=translate) -> ThreatSummary:
    """Describe only visible, last-observed threats; no hidden-board inference."""
    attack_values = [m.attack for m in board if m.attack is not None]
    health_values = [m.health for m in board if m.health is not None]
    if not board:
        return ThreatSummary(None, None, None, None, (tr("No observed opponent board."),))
    total_attack = sum(attack_values) if len(attack_values) == len(board) else None
    total_health = sum(health_values) if len(health_values) == len(board) else None
    highest_attack = max(attack_values, default=None)
    highest_health = max(health_values, default=None)
    keywords = Counter(keyword for minion in board for keyword in minion.keywords)
    signals = []
    if total_attack is not None and total_health is not None:
        signals.append(tr("Observed board total {attack}/{health}.", attack=total_attack, health=total_health))
    if highest_attack is not None and highest_attack >= 20:
        signals.append(tr("High-attack threat: {attack} ATK observed.", attack=highest_attack))
    if highest_health is not None and highest_health >= 30:
        signals.append(tr("Large health wall: {health} HP observed.", health=highest_health))
    for keyword, title in (("POISONOUS", "Poisonous"), ("VENOMOUS", "Venomous"),
                           ("DIVINE_SHIELD", "Divine Shield"), ("TAUNT", "Taunt"),
                           ("WINDFURY", "Windfury"), ("REBORN", "Reborn")):
        if keywords[keyword]:
            signals.append(tr("{keyword} ×{count}.", keyword=tr(title), count=keywords[keyword]))
    if not signals:
        signals.append(tr("Visible stats are incomplete; no numeric threat summary."))
    return ThreatSummary(total_attack, total_health, highest_attack, highest_health, tuple(signals))
