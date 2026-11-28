from __future__ import annotations

from dataclasses import replace
import unittest

from cards_db import Card, CardsDatabase
from parser import BattlegroundsParser, BattlegroundsState, MinionStats, ObservedCard, PendingChoice
from recruit_advisor import recruit_advice


def minion(card_id, entity, attack, health):
    return MinionStats(entity, card_id, "", attack, health, health)


class RecruitPlannerTests(unittest.TestCase):
    def setUp(self):
        self.cards = CardsDatabase()
        self.cards.add([
            Card("A", "骨架", 1, 1, 1, "Neutral"),
            Card("B", "护卫", 3, 4, 6, "BEAST", races=("BEAST",)),
            Card("C", "强援", 5, 14, 18, "BEAST", races=("BEAST",)),
            Card("D", "成长核心", 4, 4, 4, "BEAST", "At the end of your turn, give your Beasts +2/+2.", races=("BEAST",)),
            Card("BG28_897", "酒馆菜品香蕉", 1, None, None, "Neutral", "Give a minion +2/+2.", card_type="BATTLEGROUND_SPELL"),
            Card("BG36_624", "修理", 3, None, None, "Neutral", "Give a minion +4/+8.", card_type="BATTLEGROUND_SPELL"),
            Card("BG20_GEM", "鲜血宝石", None, None, None, "Neutral", "Give a minion +1/+1.", card_type="SPELL"),
            Card("TB_BaconShop_HP_010", "圣光恩泽", None, None, None, "Neutral", "Give a minion Divine Shield.", card_type="HERO_POWER"),
        ])
        self.weak = minion("A", "a", 1, 1)
        self.guard = minion("B", "b", 4, 6)
        self.powerful = minion("C", "c", 14, 18)
        self.core = minion("D", "d", 4, 4)
        self.state = BattlegroundsState(active=True, local_player="1", health=30, round=5,
                                       tavern_tier=3, gold=5, hand_size=0, shop_verified=True,
                                       board_stats=[self.weak, self.guard],
                                       shop_stats=[self.powerful],
                                       action_costs={"Buy": 3, "Refresh": 1, "Freeze": 0, "Upgrade": 4})

    def advice(self, **fields):
        return recruit_advice(replace(self.state, **fields), self.cards)

    def top(self, **fields):
        return self.advice(**fields)["plans"][0]

    def test_compares_buy_and_play_as_one_plan(self):
        recommendation = self.top(health=8)
        self.assertEqual(recommendation["steps"][:2], ["买下强援", "打出强援"])
        self.assertEqual(recommendation["remaining_gold"], 2)

    def test_free_development_buys_turn_time_before_spending(self):
        recommendation = self.top(gold=0, hand_size=1, hand_stats=[self.powerful], playable_minions={"c"})
        self.assertEqual(recommendation["steps"][0], "打出强援")

    def test_strong_stable_board_can_level_when_market_is_bad(self):
        strong_board = [replace(self.powerful, entity_id=str(i)) for i in range(7)]
        recommendation = self.top(health=37, board_stats=strong_board, shop_stats=[self.weak])
        self.assertEqual(recommendation["kind"], "level")

    def test_can_freeze_unaffordable_upgrade_and_never_double_freeze(self):
        self.assertEqual(self.top(gold=1)["kind"], "freeze")
        self.assertEqual(self.advice(gold=1, shop_frozen=True)["plans"], [])

    def test_refresh_requires_reserve_and_visible_weak_shop(self):
        board = [replace(self.guard, entity_id=str(i)) for i in range(7)]
        costs = {"Buy": 3, "Refresh": 1, "Freeze": 0}
        self.assertEqual(self.top(gold=4, action_costs=costs, board_stats=board, shop_stats=[self.weak])["kind"], "roll")
        plans = self.advice(gold=3, action_costs=costs, board_stats=board, shop_stats=[self.weak])["plans"]
        self.assertFalse(any(plan["kind"] == "roll" for plan in plans))

    def test_sell_to_fund_a_purchase_only_uses_logged_refund(self):
        costs = {"Buy": 3}
        rec = self.top(gold=2, health=9, action_costs=costs, sell_values={"a": 1})
        self.assertEqual(rec["steps"], ["卖掉骨架", "买下强援", "打出强援"])
        self.assertFalse(self.advice(gold=2, action_costs=costs)["plans"])

    def test_full_hand_can_play_first_but_not_buy_first(self):
        plans = self.advice(hand_size=10, hand_stats=[self.core], playable_minions={"d"})["plans"]
        self.assertTrue(plans and plans[0]["kind"] == "play")
        self.assertFalse(any(plan["kind"] == "buy" for plan in plans))

    def test_partial_shop_cannot_drive_gold_spend(self):
        advice = self.advice(shop_verified=False)
        self.assertFalse(advice["plans"])
        self.assertIn("商店来源", advice["notice"])

    def test_third_copy_is_a_terminal_plan(self):
        plans = self.advice(gold=3, board_stats=[self.guard, replace(self.guard, entity_id="b2")],
                            shop_stats=[replace(self.guard, entity_id="b3")], action_costs={"Buy": 3})["plans"]
        self.assertEqual(plans[0]["steps"], ["买下护卫（凑三连）"])

    def test_known_targeted_spell_and_ready_hero_power(self):
        buff = ObservedCard("s", "BG36_624", "", 2, True)
        power = ObservedCard("p", "TB_BaconShop_HP_010", "", 1, True)
        rec = self.top(gold=2, health=9, action_costs={}, hand_size=1, hand_actions=[buff], hero_power=power)
        self.assertEqual(rec["kind"], "spell")
        self.assertIn("使用修理", rec["steps"][0])
        self.assertEqual(self.top(gold=1, action_costs={}, hero_power=power)["kind"], "hero")
        self.assertFalse(self.advice(gold=1, action_costs={}, hero_power=replace(power, playable=False))["plans"])

    def test_gem_value_must_be_observed(self):
        gem = ObservedCard("gem", "BG20_GEM", "", 0, True)
        self.assertFalse(self.advice(gold=0, action_costs={}, hand_size=1, hand_actions=[gem])["plans"])
        self.assertEqual(self.top(gold=0, action_costs={}, hand_size=1, hand_actions=[gem],
                                  blood_gem_size=(2, 4))["kind"], "spell")

    def test_special_shop_and_choice_suspend_regular_recommendations(self):
        self.assertEqual(self.advice(special_shop=True)["goal"], "特殊酒馆")
        self.assertEqual(self.advice(log_capped=True)["goal"], "日志已暂停")
        self.assertEqual(self.advice(in_combat=True), {})
        choice = PendingChoice("GENERAL", "TB_BaconShop_Triples_01",
                               (ObservedCard("1", "A", ""), ObservedCard("2", "C", "")))
        self.assertEqual(self.top(choice=choice)["steps"], ["优先考虑强援"])
        heroes = replace(choice, kind="MULLIGAN")
        self.assertEqual(self.advice(choice=heroes)["goal"], "选择英雄")
        self.assertNotIn("plans", self.advice(choice=heroes))


class DecisionLogTests(unittest.TestCase):
    def setUp(self):
        self.parser = BattlegroundsParser(lambda state: None, local_player="3")
        self.send("GameType=GT_BATTLEGROUNDS", "Player EntityID=1 PlayerID=3",
                  "tag=RESOURCES value=6", "tag=NUM_CARDS_IN_HAND value=8",
                  "Player EntityID=2 PlayerID=11", "tag=BACON_DUMMY_PLAYER value=1")

    def send(self, *lines):
        for line in lines:
            self.parser.consume(line)
        self.parser.flush()

    def test_shops_do_not_include_foreign_minions_and_spells_count_in_hand(self):
        self.send("FULL_ENTITY - Creating ID=14 CardID=BG_TEST_A", "tag=CARDTYPE value=MINION",
                  "tag=CONTROLLER value=11", "tag=ZONE value=PLAY", "tag=ATK value=3", "tag=HEALTH value=4", "tag=FROZEN value=1",
                  "FULL_ENTITY - Creating ID=15 CardID=BG_TEST_B", "tag=CARDTYPE value=MINION",
                  "tag=CONTROLLER value=4", "tag=ZONE value=PLAY", "tag=ATK value=4", "tag=HEALTH value=5",
                  "FULL_ENTITY - Creating ID=16 CardID=BG20_GEM", "tag=CARDTYPE value=SPELL",
                  "tag=CONTROLLER value=3", "tag=ZONE value=HAND", "tag=COST value=0")
        state = self.parser.state
        self.assertTrue(state.shop_verified)
        self.assertTrue(state.shop_frozen)
        self.assertEqual([minion.card_id for minion in state.shop_stats], ["BG_TEST_A"])
        self.assertEqual([spell.card_id for spell in state.hand_actions], ["BG20_GEM"])
        self.assertEqual(state.hand_size, 8)
        self.send("TAG_CHANGE Entity=2 tag=BACON_CURRENT_COMBAT_PLAYER_ID value=4")
        self.assertFalse(self.parser.state.shop_verified)
        self.assertEqual(self.parser.state.shop_stats, [])

    def test_complete_discover_choices_are_observed_and_cleared(self):
        self.send("D 00:00:00 GameState.DebugPrintEntityChoices() - id=1 Player=测试玩家 TaskList=7 ChoiceType=GENERAL CountMin=1 CountMax=1",
                  "D 00:00:00 GameState.DebugPrintEntityChoices() - Source=[entityName=奖励 id=15 zone=HAND cardId=TB_BaconShop_Triples_01 player=3]",
                  "D 00:00:00 GameState.DebugPrintEntityChoices() - Entities[0]=[entityName=卡牌甲 id=16 zone=SETASIDE cardId=BG_TEST_A player=3]",
                  "D 00:00:00 GameState.DebugPrintEntityChoices() - Entities[1]=[entityName=卡牌乙 id=17 zone=SETASIDE cardId=BG_TEST_B player=3]")
        self.assertEqual(self.parser.state.choice.source, "TB_BaconShop_Triples_01")
        self.assertEqual([item.card_id for item in self.parser.state.choice.options], ["BG_TEST_A", "BG_TEST_B"])
        self.send("D 00:00:01 GameState.SendChoices() - id=1 ChoiceType=GENERAL")
        self.assertIsNone(self.parser.state.choice)

    def test_timewarp_market_is_identified_by_observed_card(self):
        self.send("FULL_ENTITY - Creating ID=14 CardID=BG34_Giant_001", "tag=CARDTYPE value=MINION",
                  "tag=CONTROLLER value=11", "tag=ZONE value=PLAY", "tag=ATK value=3", "tag=HEALTH value=4")
        self.assertTrue(self.parser.state.special_shop)
