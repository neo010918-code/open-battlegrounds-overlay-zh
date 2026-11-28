"""Native AppKit bridge tests use only temporary local state files."""
from __future__ import annotations

import json
import tempfile
import time
import unittest
from pathlib import Path

from cards_db import Card, CardsDatabase
from combat import coverage
from demo import TRAINING_CARDS
from native_feed import NativeStatePublisher
from parser import BattlegroundsParser, BattlegroundsState, MinionStats


def minion(identity: str, card_id: str, attack: int, health: int) -> MinionStats:
    return MinionStats(identity, card_id, "", attack, health, health)


class NativeFeedTests(unittest.TestCase):
    def test_named_gold_updates_survive_synced_stream_and_next_match(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state_file = root / "state.json"
            publisher = NativeStatePublisher(state_file, root, locale="zhCN")
            parser = BattlegroundsParser(publisher.publish, publish_interval=1)
            try:
                for player, name, gold in ((3, "示例牌手#1234", 6), (5, "另一个玩家#5678", 7)):
                    for method, payload in (
                        ("GameState.DebugPrintPower", "CREATE_GAME"),
                        ("GameState.DebugPrintGame", "GameType=GT_BATTLEGROUNDS"),
                        ("GameState.DebugPrintGame", f"PlayerID={player}, PlayerName={name}"),
                        ("GameState.DebugPrintGame", "PlayerID=11, PlayerName=鲍勃"),
                        ("PowerTaskList.DebugPrintPower", "CREATE_GAME"),
                        ("PowerTaskList.DebugPrintPower", f"Player EntityID=8 PlayerID={player}"),
                        ("PowerTaskList.DebugPrintPower", "Player EntityID=9 PlayerID=11"),
                        ("PowerTaskList.DebugPrintPower", "tag=BACON_DUMMY_PLAYER value=1"),
                        ("PowerTaskList.DebugPrintPower", f"TAG_CHANGE Entity={name} tag=RESOURCES value={gold}"),
                        ("PowerTaskList.DebugPrintPower", f"TAG_CHANGE Entity={name} tag=RESOURCES_USED value=3"),
                        ("PowerTaskList.DebugPrintPower", f"TAG_CHANGE Entity={name} tag=PLAYER_TECH_LEVEL value=4"),
                        ("PowerTaskList.DebugPrintPower", "TAG_CHANGE Entity=鲍勃 tag=RESOURCES value=10"),
                    ):
                        parser.consume(f"D 23:00:00.0000000 {method}() - {payload}")
                    parser.flush()
                    payload = json.loads(state_file.read_text(encoding="utf-8"))
                    self.assertEqual(parser.state.local_player, str(player))
                    self.assertEqual((payload["phase"], payload["gold"], payload["tier"]), ("recruit", gold - 3, 4))
                    self.assertNotIn(name, state_file.read_text(encoding="utf-8"))
                    self.assertNotIn("等待读取玩家、金币", payload["advisor"]["notice"])
            finally:
                publisher.close()

    def test_native_host_has_compact_phase_specific_display(self):
        source = (Path(__file__).resolve().parents[1] / "native_macos" / "OpenBattlegroundsOverlay.m").read_text(encoding="utf-8")
        self.assertIn("@interface CombatOddsView", source)
        self.assertIn("战斗估算", source)
        self.assertIn("部分机制", source)
        self.assertIn("下一步", source)
        self.assertNotIn("95%% 胜率区间", source)
        self.assertIn("酒馆战棋助手", source)

    def test_private_atomic_feed_contains_recruit_and_combat_data(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            state_file = root / "native_overlay_state.json"
            cards = CardsDatabase(root)
            cards.add(TRAINING_CARDS)
            publisher = NativeStatePublisher(state_file, root)
            try:
                publisher.publish_cards(cards, "Training cards loaded")
                state = BattlegroundsState(active=True, local_player="1", hero_card_id="DEMO_HERO",
                                           round=6, tavern_tier=3, gold=7, health=28, armor=2,
                                           next_opponent="2", action_costs={"Buy": 3, "Refresh": 1},
                                           board_stats=[minion("own", "DEMO_BEAST", 8, 7)],
                                           opponent_stats={"2": [minion("enemy", "DEMO_GUARD", 3, 6)]},
                                           opponent_heroes={"2": "DEMO_HERO"}, opponent_rounds={"2": 5})
                publisher.publish(state)
                payload = json.loads(state_file.read_text(encoding="utf-8"))
                self.assertEqual((payload["schema"], payload["phase"], payload["round"]), (1, "recruit", 6))
                self.assertEqual(payload["board"][0]["name"], "Training beast")
                self.assertTrue(any("gold available" in line for line in payload["recruit_plan"]))
                self.assertEqual(payload["opponent"]["age"], 1)
                deadline = time.monotonic() + 3
                while time.monotonic() < deadline:
                    payload = json.loads(state_file.read_text(encoding="utf-8"))
                    if payload["odds"]["state"] == "ready":
                        break
                    time.sleep(.02)
                self.assertEqual(payload["odds"]["state"], "ready")
                self.assertIn("first_attacker", payload["odds"])
                self.assertIn(payload["odds"]["stage"], {"quick", "refined"})
                self.assertTrue(payload["turn_plan"])
                self.assertIn("coverage", payload)
            finally:
                publisher.close()

    def test_chinese_recruit_feed_uses_chinese_names_but_original_rule_text(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            rules = CardsDatabase(root)
            chinese = CardsDatabase(root, "zhCN")
            rules.add([Card("BG_TEST", "Test guard", 1, 2, 3, "Neutral", "<b>Taunt</b>", ("TAUNT",))])
            chinese.add([Card("BG_TEST", "测试卫士", 1, 2, 3, "Neutral", "<b>嘲讽</b>", ("TAUNT",))])
            cards = rules.with_display_names(chinese)
            own = MinionStats("own", "BG_TEST", "", 2, 3, 3, ("TAUNT",))
            self.assertEqual(cards.get("BG_TEST").text, "<b>Taunt</b>")
            self.assertEqual(coverage([own], cards), coverage([own], rules))
            state_file = root / "state.json"
            publisher = NativeStatePublisher(state_file, root, locale="zhCN")
            try:
                publisher.publish_cards(cards, "Cards loaded")
                publisher.publish(BattlegroundsState(active=True, local_player="1", round=3, gold=7,
                                                     action_costs={"Buy": 3, "Upgrade": 5},
                                                     board_stats=[own], shop_stats=[own]))
                payload = json.loads(state_file.read_text(encoding="utf-8"))
                self.assertEqual(payload["board"][0]["name"], "测试卫士")
                self.assertEqual(payload["board"][0]["keywords"], ["嘲讽"])
                self.assertIn("商店优先考虑 测试卫士", payload["recruit_plan"][0])
                self.assertIn("买牌需 3 金币，金币足够，操作后剩 4 金币", payload["recruit_plan"])
                self.assertEqual(payload["odds"]["title"], "等待对手场面")
            finally:
                publisher.close()
