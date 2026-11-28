"""Local search over short, observable Battlegrounds action sequences."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from functools import lru_cache
from math import sqrt
import re

from advisor import plain_text
from cards_db import CardsDatabase
from combat import CombatReport
from meta_strategy import MetaCatalog, Strategy
from parser import BattlegroundsState, MinionStats, ObservedCard


KEYWORD_VALUE = {"DIVINE_SHIELD": 1.0, "REBORN": .85, "VENOMOUS": 1.05,
                 "POISONOUS": 1.05, "WINDFURY": .45, "TAUNT": .15}
DIRECT_SPELLS = {
    "BG20_GEM", "BG28_810", "BG28_897", "BG31_880t", "BG31_880t2", "BG32_MagicItem_205t",
    "BG33_815", "BG33_Reward_012t", "BG36_624", "BG_EX1_014t", "BG_TB_006",
    "BGS_200t", "BGS_Treasures_000",
}
TRIPLE_REWARDS = {"TB_BaconShop_Triples_01", "BG27_Anomaly_101t", "BG27_Anomaly_755t"}
ALLIANCE_FLAG = "BG31_880"
KINDLE = "BG35_910"
FRIENDLY_BOUNTY = "BG33_814"
KNOWN_POWER_SHIELD = "TB_BaconShop_HP_010"
KNOWN_DELAYED_GOLD = {"BG26_135", "BG26_135_G"}
MAX_HAND = 10
MAX_BOARD = 7
SEARCH_DEPTH = 3
SEARCH_WIDTH = 18


@dataclass(frozen=True)
class Step:
    kind: str
    key: str
    text: str
    reason: str = ""


@dataclass(frozen=True)
class PlanState:
    board: tuple[MinionStats, ...]
    hand: tuple[MinionStats, ...]
    spells: tuple[ObservedCard, ...]
    shop: tuple[MinionStats, ...]
    shop_spells: tuple[ObservedCard, ...]
    hand_size: int
    tier: int
    gold: int
    steps: tuple[Step, ...] = ()
    bonus: float = 0.
    stopped: bool = False
    used_power: bool = False
    health_spent: int = 0


def _remove(items, item):
    return tuple(other for other in items if other.entity_id != item.entity_id)


def _card_text(card_id: str, cards: CardsDatabase) -> str:
    card = cards.get(card_id)
    return plain_text(card.text).strip() if card else ""


def _name(item: MinionStats | ObservedCard, cards: CardsDatabase) -> str:
    card = cards.get(item.card_id)
    return card.name if card else item.name or item.card_id


def _body(minion: MinionStats) -> float:
    if minion.attack is None or minion.health is None or minion.attack < 0 or minion.health <= 0:
        return 0.
    return (.95 * (sqrt(minion.attack + 1) - 1) + 1.13 * (sqrt(minion.health + 1) - 1)
            + sum(KEYWORD_VALUE.get(key, 0.) for key in minion.keywords) + .48)


def _material(card_id: str, cards: CardsDatabase, entity_id: str = "") -> MinionStats | None:
    card = cards.get(card_id)
    if not card or card.card_type != "MINION" or card.attack is None or card.health is None:
        return None
    return MinionStats(entity_id or card_id, card_id, card.name, card.attack, card.health, card.health,
                       tuple(key for key in card.mechanics if key in KEYWORD_VALUE))


def _spell_effect(item: ObservedCard, cards: CardsDatabase, gem_size):
    if item.card_id not in DIRECT_SPELLS and item.card_id not in {ALLIANCE_FLAG, KINDLE}:
        return None
    text = " ".join(_card_text(item.card_id, cards).split())
    if item.card_id == KINDLE:
        if not re.fullmatch(r"Give a minion \+\d+/\+\d+\. \(Improved by each Elemental you played this turn!\)", text):
            return None
        params = dict(item.script_data)
        attack, health = (params.get(f"TAG_SCRIPT_DATA_NUM_{tag}") for tag in (1, 2))
        return ("buff", attack, health) if attack is not None and health is not None and attack > 0 and health > 0 else None
    if item.card_id == ALLIANCE_FLAG:
        branches = re.fullmatch(r"Choose One - Give a minion \+(\d+)/\+(\d+); or \+(\d+)/\+(\d+)\.", text)
        if branches and (branches[1], branches[2]) == (branches[4], branches[3]):
            return "choose_buff", int(branches[1]), int(branches[2])
        return None
    gold = re.fullmatch(r"Gain (\d+) Gold\.", text)
    if gold:
        return "gold", int(gold[1]), 0
    buff = re.fullmatch(r"Give a minion \+(\d+)/\+(\d+)\.", text)
    if buff:
        if item.card_id == "BG20_GEM":
            return ("buff", *gem_size) if gem_size else None
        return "buff", int(buff[1]), int(buff[2])
    return None


class RecruitSearch:
    def __init__(self, state: BattlegroundsState, cards: CardsDatabase, report: CombatReport | None,
                 catalog: MetaCatalog = MetaCatalog()):
        self.live = state
        self.cards = cards
        self.buy_cost = state.action_costs.get("Buy")
        self.level_cost = state.action_costs.get("Upgrade")
        self.roll_cost = state.action_costs.get("Refresh")
        self.freeze_cost = state.action_costs.get("Freeze")
        self.original_board = {item.entity_id for item in state.board_stats}
        self.original_hand = {item.entity_id for item in state.hand_stats}
        self.opponent = state.opponent_stats.get(state.next_opponent, [])
        seen = state.opponent_rounds.get(state.next_opponent)
        self.age = max(0, state.round - seen) if seen is not None else None
        self.recent = self.age is not None and self.age <= 2 and bool(self.opponent)
        self.hp = (state.health + (state.armor or 0)) if state.health is not None else None
        self.danger = self.hp is not None and self.hp <= 13
        if self.recent and self.hp is not None and self.hp <= 23:
            self.danger |= sum(map(_body, self.opponent)) > 1.24 * max(1., sum(map(_body, state.board_stats)))
            if report and report.trials and not report.baseline and report.received:
                self.danger |= report.loss >= .60 and report.received[1] >= self.hp
        self.traits = lru_cache(maxsize=128)(self._traits)
        self.board_value = lru_cache(maxsize=384)(self._board_value)
        self.strategy = Strategy(state, cards, catalog, self.danger)
        self.route_value = lru_cache(maxsize=384)(self.strategy.value)

    def _traits(self, card_id: str):
        card = self.cards.get(card_id)
        text = _card_text(card_id, self.cards).lower()
        races = frozenset(card.races) - {"ALL"} if card else frozenset()
        scaling = bool(("at the end of your turn" in text or "after you" in text or "whenever you" in text)
                       and any(token in text for token in ("gain", "give", "get", "add")))
        targets = ("battlecry:" in text or "magnetic" in text) and any(
            token in text for token in ("choose", "give a ", "give another ", "target", "magnetic")
        )
        return races, scaling, targets

    def _board_value(self, board: tuple[MinionStats, ...]) -> float:
        tribes = Counter(race for minion in board for race in self.traits(minion.card_id)[0])
        value = 0.
        for minion in board:
            races, scaling, _ = self.traits(minion.card_id)
            support = max((tribes[race] - 1 for race in races), default=0)
            value += _body(minion) + .11 * min(4, support) + (.75 + .20 * support if scaling else 0.)
        return value

    def _value(self, node: PlanState) -> float:
        board_weight = 1.33 if self.danger else 1.
        # Hand cards have option value. Only deployed bodies count for this fight.
        hand = sum(.23 * _body(item) for item in node.hand)
        pairs = Counter(minion.card_id for minion in node.board + node.hand)
        pair_value = sum(.48 for count in pairs.values() if count == 2)
        return (board_weight * self.board_value(node.board) + hand + pair_value
                + self.route_value(node.board, node.hand)
                + .12 * node.gold + node.bonus - .09 * len(node.steps))

    def _buy(self, node: PlanState):
        if self.buy_cost is None or node.gold < self.buy_cost or node.hand_size >= MAX_HAND:
            return
        owned = Counter(item.card_id for item in node.board + node.hand)
        for item in node.shop:
            if not _body(item):
                continue
            name = _name(item, self.cards)
            card = self.cards.get(item.card_id)
            triple = owned[item.card_id] == 2 and card and not card.is_golden
            text = f"买下{name}" + ("（凑三连）" if triple else "")
            reason = ("场上或手里已有两张，合成后再按新局面判断。"
                      if triple else self.strategy.buy_reason(item, node.board, node.hand)
                      if not self.danger and self.live.round >= 5 else "")
            if not reason:
                reason = ("这张能在当前回合补场，先稳定血量再投入成长牌。" if self.danger else
                          "用可见商店补场，给后续的三连和转型留空间。")
            yield replace(node, hand=node.hand + (item,), shop=_remove(node.shop, item),
                          hand_size=node.hand_size + 1, gold=node.gold - self.buy_cost,
                          steps=node.steps + (Step("buy", item.entity_id, text, reason),),
                          bonus=node.bonus + (2.35 if triple and not self.danger else .75 if triple else 0.),
                          stopped=bool(triple))

    def _play(self, node: PlanState):
        if len(node.board) >= MAX_BOARD:
            return
        for item in node.hand:
            if item.entity_id in self.original_hand and item.entity_id not in self.live.playable_minions:
                continue
            if self.traits(item.card_id)[2]:
                continue
            body = item if _body(item) else _material(item.card_id, self.cards, item.entity_id)
            if body and _body(body):
                damage = self._damage_on_play(item.card_id, node.board)
                if damage and (self.hp is None or node.health_spent + damage >= self.hp):
                    continue
                future_gold = self._future_gold(item.card_id)
                reason = ("补场并留金币给下回合，可以作为升本或转型的过渡。"
                          if future_gold else "手牌可以直接补上战力，保留当前金币。")
                if damage:
                    reason = f"可补场，预计会承受 {damage} 点自伤。"
                yield replace(node, board=node.board + (body,), hand=_remove(node.hand, item),
                              hand_size=node.hand_size - 1, steps=node.steps + (
                                  Step("play", item.entity_id, f"打出{_name(item, self.cards)}",
                                       reason),
                              ), bonus=node.bonus + future_gold - damage * (.95 if self.danger else .38),
                              health_spent=node.health_spent + damage)

    def _damage_on_play(self, card_id: str, board: tuple[MinionStats, ...]) -> int:
        if "DEMON" not in self.traits(card_id)[0]:
            return 0
        if any(item.card_id in {"BG32_873", "BG32_873_G"} for item in board):
            return 0
        return sum(item.card_id in {"BGS_004", "TB_BaconUps_079", "BGS_004_G"} for item in board)

    def _future_gold(self, card_id: str) -> float:
        if card_id not in KNOWN_DELAYED_GOLD:
            return 0.
        text = _card_text(card_id, self.cards)
        match = re.fullmatch(r"Battlecry:\s+Gain (\d+) Gold next turn\.", text, re.I)
        return int(match[1]) * (.16 if self.danger else .88 if self.live.round <= 6 else .58) if match else 0.

    def _sell(self, node: PlanState):
        needs_gold = self.buy_cost is not None and node.gold < self.buy_cost and bool(node.shop)
        if len(node.board) < 2 or (len(node.board) < 6 and not needs_gold):
            return
        owned = Counter(minion.card_id for minion in node.board + node.hand)
        for item in sorted(node.board, key=_body)[:3]:
            # Preserve pairs, repeatable engines, and newly played unknown sale values.
            if (item.entity_id not in self.original_board or owned[item.card_id] > 1
                    or self.traits(item.card_id)[1] or not _body(item)
                    or self.strategy.protect(item, node.board, node.hand)):
                continue
            refund = self.live.sell_values.get(item.entity_id, 0)
            if needs_gold and len(node.board) < 6 and refund == 0:
                continue
            step = Step("sell", item.entity_id, f"卖掉{_name(item, self.cards)}",
                        "先腾出位置，再完成后续的补强。" if len(node.board) >= 6 else "出售收益已记录，用来补购买费用。")
            yield replace(node, board=_remove(node.board, item), gold=node.gold + refund,
                          steps=node.steps + (step,))

    def _cast(self, node: PlanState):
        for item in node.spells:
            cost = 0 if item.cost is None and item.card_id in TRIPLE_REWARDS else item.cost
            if not item.playable or cost is None or not 0 <= cost <= node.gold:
                continue
            name = _name(item, self.cards)
            effect = _spell_effect(item, self.cards, self.live.blood_gem_size)
            after = replace(node, spells=_remove(node.spells, item), hand_size=node.hand_size - 1,
                            gold=node.gold - cost)
            if item.card_id in TRIPLE_REWARDS and node.hand_size > 0:
                tier = dict(item.script_data).get("TAG_SCRIPT_DATA_NUM_1")
                target = f"{tier} 本随从" if item.card_id == "TB_BaconShop_Triples_01" and tier and 1 <= tier <= 7 else "候选"
                yield replace(after, bonus=node.bonus + (2.40 if not self.danger else 1.65), stopped=True,
                              steps=node.steps + (Step("discover", item.entity_id, f"使用{name}",
                                                        f"打开{target}后，再按实际选项评估。"),))
            elif (item.card_id == FRIENDLY_BOUNTY and cost == 0
                  and _card_text(item.card_id, self.cards) == "Get a random minion of your most common type."
                  and any(self.traits(minion.card_id)[0] for minion in node.board)):
                yield replace(after, bonus=node.bonus + .9, stopped=True, steps=node.steps + (
                    Step("spell", item.entity_id, f"使用{name}", "免费获得一个随机随从，拿到后再评估。"),
                ))
            elif effect:
                kind, first, second = effect
                if kind == "gold":
                    yield replace(after, gold=after.gold + first, steps=node.steps + (
                        Step("spell", item.entity_id, f"使用{name}", f"增加 {first} 金币，扩大本回合可用操作。"),
                    ))
                else:
                    targets = sorted((minion for minion in node.board if _body(minion)),
                                     key=lambda minion: (self.traits(minion.card_id)[1], _body(minion)), reverse=True)
                    variants = ((first, second), (second, first)) if kind == "choose_buff" and first != second else ((first, second),)
                    for attack, health in variants:
                        for target in targets[:2]:
                            buffed = replace(target, attack=target.attack + attack, health=target.health + health,
                                             max_health=target.max_health + health if target.max_health is not None else None)
                            amount = f"+{attack}/+{health}"
                            branch = f"（选 {amount}）" if kind == "choose_buff" else ""
                            step = Step("spell", f"{item.entity_id}:{target.entity_id}",
                                        f"对{_name(target, self.cards)}使用{name}{branch}", f"给指定随从 {amount}。")
                            yield replace(after, board=tuple(buffed if minion == target else minion for minion in node.board),
                                          steps=node.steps + (step,))

    def _buy_spell(self, node: PlanState):
        if node.hand_size >= MAX_HAND:
            return
        for card in node.shop_spells:
            effect = _spell_effect(card, self.cards, self.live.blood_gem_size)
            if (not card.playable or card.cost is None or not 0 <= card.cost <= node.gold
                    or not effect or effect[0] not in {"buff", "choose_buff"} or not node.board):
                continue
            yield replace(node, gold=node.gold - card.cost, hand_size=node.hand_size + 1,
                          shop_spells=_remove(node.shop_spells, card), spells=node.spells + (replace(card, cost=0),),
                          steps=node.steps + (Step("buy_spell", card.entity_id, f"购买法术{_name(card, self.cards)}",
                                                   "可以接着给场上随从加身材。"),))

    def _hero_power(self, node: PlanState):
        power = self.live.hero_power
        if (node.used_power or not power or not power.playable or power.card_id != KNOWN_POWER_SHIELD
                or power.cost is None or not 0 <= power.cost <= node.gold
                or _card_text(power.card_id, self.cards) != "Give a minion Divine Shield."):
            return
        targets = [item for item in node.board if _body(item) and "DIVINE_SHIELD" not in item.keywords]
        for target in sorted(targets, key=_body, reverse=True)[:2]:
            board = tuple(replace(item, keywords=item.keywords + ("DIVINE_SHIELD",)) if item == target else item
                          for item in node.board)
            yield replace(node, board=board, gold=node.gold - power.cost, used_power=True, steps=node.steps + (
                Step("hero", target.entity_id, f"使用英雄技能，给{_name(target, self.cards)}圣盾",
                     "技能已就绪，目标目前没有圣盾。"),
            ))

    def _tavern(self, node: PlanState):
        if self.level_cost is not None and node.gold >= self.level_cost and node.tier == self.live.tavern_tier and node.tier < 7:
            next_tier = node.tier + 1
            target = self.strategy.tier_target(node.board, node.hand, next_tier)
            remaining = node.gold - self.level_cost
            buy_after_level = self.buy_cost is not None and remaining >= self.buy_cost
            stable = len(node.board) >= min(MAX_BOARD, node.tier + 1)
            # The cost of leveling is highest when it consumes the turn and leaves a weak board.
            tier_bonus = .25 if self.danger else 2.25 + .80 * stable + .40 * buy_after_level
            if not self.danger and target and (stable or buy_after_level):
                tier_bonus += 1.60
                reason = f"升本后能找{target}，本回合还剩 {remaining} 金币。"
            elif node.tier == 1 and self.live.round == 2 and node.board and not self.danger:
                tier_bonus += 1.25
                reason = f"场上有 {len(node.board)} 个随从，升二本后还剩 {remaining} 金币。"
            else:
                reason = f"升本花 {self.level_cost} 金币，剩 {remaining} 金币，场上有 {len(node.board)} 个随从。"
            yield replace(node, tier=next_tier, gold=remaining, bonus=node.bonus + tier_bonus,
                          steps=node.steps + (Step("level", "", f"升到{node.tier + 1}本",
                                                   reason),))

        if not node.shop or self.buy_cost is None:
            return
        base = self._board_value(node.board)
        owned = Counter(item.card_id for item in node.hand + node.board)
        eligible = [item for item in node.shop if _body(item)]
        if not eligible:
            return
        upgrades = {item.entity_id: self.strategy.buy_reason(item, node.board, node.hand) for item in eligible}
        best = max(eligible, key=lambda item: _body(item) + (2. if owned[item.card_id] == 2 else 0.)
                   + (2.8 if upgrades[item.entity_id] and not self.danger else 0.))
        copies = owned[best.card_id]
        weakest = min(map(_body, node.board), default=0.) if len(node.board) == MAX_BOARD else 0.
        delta = _body(best) - weakest
        has_core = bool(upgrades[best.entity_id]) and not self.danger and self.live.round >= 5
        if (self.freeze_cost is not None and not self.live.shop_frozen and node.gold >= self.freeze_cost
                and node.gold < self.buy_cost and (delta >= 3.1 or copies == 2 or has_core)
                and (self.live.round > 4 or not node.steps or copies == 2)):
            reason = ("冻结留住这张核心，本回合买不起，下回合可接现有体系。" if has_core else
                      "现在买不起这张潜在补强或三连牌，冻结可留到下回合。")
            yield replace(node, gold=node.gold - self.freeze_cost, stopped=True,
                          bonus=node.bonus + min(2.15, max(.4, .65 + .35 * delta))
                          + (1.25 if copies == 2 else 0.) + (.70 if has_core else 0.),
                          steps=node.steps + (
                              Step("freeze", best.entity_id, f"冻结酒馆，留住{_name(best, self.cards)}",
                                   reason),))
        if (self.roll_cost is not None and node.gold >= self.roll_cost + self.buy_cost
                and len(node.board) >= 3 and copies != 2 and not any(upgrades.values())
                and delta < (1.6 if base >= 7 else 1.2)):
            reason = ("商店里缺少当前体系的核心或足够补强，保留一张购买的钱再搜。"
                      if self.strategy.active(node.board, node.hand) else
                      "当前商店补强有限，刷新后仍有金币购买。看到新牌后重新判断。")
            yield replace(node, gold=node.gold - self.roll_cost, stopped=True,
                          bonus=node.bonus + (1.0 if self.live.round <= 4 else 1.65),
                          steps=node.steps + (Step("roll", "", "刷新酒馆",
                                                   reason),))

    def children(self, node: PlanState):
        if node.stopped:
            return
        yield from self._play(node)
        yield from self._cast(node)
        yield from self._hero_power(node)
        if self.live.shop_verified:
            yield from self._buy(node)
            yield from self._buy_spell(node)
            yield from self._sell(node)
            yield from self._tavern(node)

    def _ranked_plans(self) -> list[tuple[float, PlanState]]:
        state = self.live
        start = PlanState(tuple(state.board_stats), tuple(state.hand_stats), tuple(state.hand_actions),
                          tuple(state.shop_stats), tuple(state.shop_spells),
                          state.hand_size if state.hand_size is not None else len(state.hand_stats) + len(state.hand_actions),
                          state.tavern_tier, state.gold)
        base = self._value(start)
        beam = [start]
        best = {}
        for _ in range(SEARCH_DEPTH):
            siblings = {}
            for node in beam:
                for candidate in self.children(node):
                    first = candidate.steps[0]
                    branch = (first.kind, first.key)
                    # Feasible standalone sales are shown only with a follow-up.
                    useful = (candidate.steps[-1].kind != "sell"
                              and (first.kind != "buy_spell" or any(step.kind == "spell" for step in candidate.steps))
                              and (first.kind != "sell" or any(step.kind in {"play", "buy"} for step in candidate.steps)))
                    score = self._value(candidate) - base
                    if useful and score > best.get(branch, (0., start))[0]:
                        best[branch] = score, candidate
                    key = (branch, candidate.gold, candidate.tier, candidate.used_power, candidate.health_spent,
                           tuple(sorted((item.entity_id, item.attack, item.health, item.keywords) for item in candidate.board)),
                           tuple(item.entity_id for item in candidate.hand),
                           tuple(item.entity_id for item in candidate.spells), candidate.stopped)
                    if not candidate.stopped and score > siblings.get(key, (-float("inf"), start))[0]:
                        siblings[key] = score, candidate
            beam = [node for _, node in sorted(siblings.values(), key=lambda item: item[0], reverse=True)[:SEARCH_WIDTH]]
        return sorted((entry for entry in best.values() if entry[0] >= .33),
                      key=lambda item: item[0], reverse=True)

    def action_scores(self) -> dict[str, float]:
        scores = {}
        for score, candidate in self._ranked_plans():
            scores.setdefault(candidate.steps[0].kind, round(score, 4))
        return scores

    def plans(self, preference: dict[str, float] | None = None) -> list[dict]:
        ranked = self._ranked_plans()
        original = ranked[0][1].steps[0] if ranked else None
        if preference and original and not self.danger:
            runner_up = next((entry for entry in ranked if entry[1].steps[0].kind != original.kind), None)
            if runner_up:
                first, second = sorted((original.kind, runner_up[1].steps[0].kind))
                adjustment = preference.get(f"{first}|{second}", 0.)
                if ((adjustment > 0 and runner_up[1].steps[0].kind == first)
                        or (adjustment < 0 and runner_up[1].steps[0].kind == second)):
                    if ranked[0][0] - runner_up[0] < abs(adjustment):
                        ranked.remove(runner_up)
                        ranked.insert(0, runner_up)
        result = []
        first_kinds = Counter()
        for _, candidate in ranked:
            first = candidate.steps[0]
            if first_kinds[first.kind] >= (2 if first.kind == "buy" else 1):
                continue
            first_kinds[first.kind] += 1
            result.append({"kind": first.kind, "steps": [step.text for step in candidate.steps],
                           "reason": first.reason, "remaining_gold": candidate.gold})
            if len(result) == 1 and first != original:
                result[0]["study_adjusted"] = True
            if len(result) == 3:
                break
        return result


def _choice_advice(state: BattlegroundsState, cards: CardsDatabase, catalog: MetaCatalog) -> dict:
    choice = state.choice
    options = choice.options
    names = [_name(item, cards) for item in options]
    bodies = [_material(item.card_id, cards, item.entity_id) for item in options]
    if choice.kind == "MULLIGAN":
        return {"goal": "选择英雄", "options": names, "notice": "已识别候选英雄。缺少当前版本和相应分段的英雄数据。"}
    if not options:
        return {"goal": "选择牌/效果", "notice": "正在等候完整候选。"}
    if not all(bodies):
        return {"goal": "选择牌/效果", "options": names, "notice": "已列出候选。此类效果需要结合实际机制判断。"}
    search = RecruitSearch(state, cards, None, catalog)
    board = tuple(state.board_stats)
    hand = tuple(state.hand_stats)
    flexible = [item for item in board if not search.strategy.protect(item, board, hand)]
    weakest = min(flexible, key=_body, default=None) if len(board) >= MAX_BOARD else None
    slot_board = tuple(item for item in board if item != weakest)
    copies = Counter(minion.card_id for minion in state.board_stats + state.hand_stats)
    scored = sorted(zip(names, bodies), key=lambda pair: (
        search.board_value(slot_board + (pair[1],)) + search.route_value(slot_board + (pair[1],), hand)
        + (1.8 if copies[pair[1].card_id] == 2 else 0.)
    ), reverse=True)
    return {"goal": "发现随从", "options": [name for name, _ in scored], "plans": [
        {"kind": "choice", "steps": [f"优先考虑{scored[0][0]}"], "reason": "比较了候选随从的身材、阵容配合及凑三连机会。"}
    ], "notice": "特殊发现、三连奖励和卡牌效果会影响实际价值。"}


def recruit_advice(state: BattlegroundsState, cards: CardsDatabase, report: CombatReport | None = None,
                   catalog: MetaCatalog = MetaCatalog(), preference: dict[str, float] | None = None) -> dict:
    if state.in_combat or state.result:
        return {}
    if state.log_capped:
        return {"goal": "日志已暂停", "notice": "达到日志大小上限，请重启炉石后再看建议。"}
    if state.choice:
        return _choice_advice(state, cards, catalog)
    if not state.active:
        return {}
    if not state.shopping_open:
        return {}
    if state.special_shop:
        return {"goal": "特殊酒馆", "notice": "已识别特殊酒馆。使用独立货币或规则时，普通金币建议已暂停。"}
    if not state.local_player or state.gold is None:
        return {"goal": "读取局面", "notice": "等待读取玩家、金币和商店。"}
    search = RecruitSearch(state, cards, report, catalog)
    plans = search.plans(preference)
    if plans:
        notice = ("对手强度参考最近两回合见过的场面。"
                  if search.recent else "按当前能看到的场面和资源评估，对手信息不足。")
    else:
        notice = "当前没有足够依据推荐操作。"
    if not state.shop_verified:
        notice += " 商店来源尚未确认，已暂停买卖、刷新和升本建议。"
    strategy = search.strategy
    patch = strategy.catalog.patch
    meta_status = ("双打使用通用运营建议。" if state.mode == "duos" else
                   f"{patch} 单排 · 终局阵容样本" if strategy.placements else "当前暂无匹配的阵容样本。")
    return {"goal": strategy.stage, "plans": plans, "notice": notice,
            "directions": strategy.directions(), "meta_status": meta_status}
