from dataclasses import replace
from datetime import date
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cards_db import Card, CardsDatabase
from meta_strategy import PATCH, ROUTES, MetaCatalog, Strategy
from parser import BattlegroundsParser, BattlegroundsState, MinionStats
from recruit_advisor import recruit_advice


def minion(entity, card, attack, health):
    return MinionStats(entity, card, "", attack, health, health)


class MetaStrategyTests(unittest.TestCase):
    def setUp(self):
        self.cards = CardsDatabase()
        ids = [("BG29_813", "持久诗人", 4, (2, 3)), ("BG36_245", "符文奥术师", 4, (3, 4)),
               ("BG36_241", "辩护者", 6, (4, 4)), ("BG21_015", "泰蕾苟萨", 2, (4, 4))]
        self.cards.add([
            Card(key, name, tier, stats[0], stats[1], "DRAGON", races=("DRAGON",), dbf_id=index)
            for index, (key, name, tier, stats) in enumerate(ids, 101)
        ] + [
            Card("BG29_813_G", "金色诗人", 4, 4, 6, "DRAGON", races=("DRAGON",),
                 dbf_id=105, render_dbf_id=101, is_golden=True),
            Card("FILL", "过渡大怪", 4, 11, 12, "Neutral"),
        ])
        self.poet = minion("1", "BG29_813", 2, 3)
        self.arc = minion("2", "BG36_245", 3, 4)
        self.tare = minion("3", "BG21_015", 4, 4)
        self.filler = minion("4", "FILL", 11, 12)
        self.state = BattlegroundsState(active=True, mode="solo", local_player="1", round=7, health=35, gold=3,
                                       tavern_tier=4, board_stats=[self.poet, self.tare], shop_verified=True,
                                       shop_stats=[self.arc, self.filler], action_costs={"Buy": 3, "Freeze": 0})
        self.catalog = MetaCatalog(PATCH, ROUTES)

    def advice(self, **fields):
        return recruit_advice(replace(self.state, **fields), self.cards, catalog=self.catalog)

    def test_core_beats_larger_body_only_when_the_turn_can_invest(self):
        self.assertEqual(self.advice()["plans"][0]["steps"][0], "买下符文奥术师")
        self.assertIn("配套", self.advice()["plans"][0]["reason"])
        self.assertEqual(self.advice(health=8)["plans"][0]["steps"][0], "买下过渡大怪")
        self.assertEqual(self.advice(round=3)["plans"][0]["steps"][0], "买下过渡大怪")

    def test_hand_core_and_gold_gaps_are_actionable(self):
        feed = self.advice(board_stats=[self.tare], hand_stats=[self.poet], hand_size=1, gold=0,
                           shop_stats=[self.arc])
        self.assertEqual(feed["plans"][0]["steps"][0], "冻结酒馆，留住符文奥术师")
        self.assertIn("手里 持久诗人", feed["directions"][0]["cards"])
        self.assertIn("商店 符文奥术师", feed["directions"][0]["cards"])

    def test_neutral_body_does_not_force_direction_and_duos_avoids_solo_stats(self):
        self.assertEqual(self.advice(board_stats=[self.filler])["directions"], [])
        self.assertEqual(self.advice(mode="duos")["directions"], [])
        self.assertEqual(self.advice(build_number="1")["directions"], [])
        self.assertEqual(self.advice(shop_verified=False)["plans"], [])

    def test_golden_core_counts_and_is_kept_when_replacing(self):
        golden = replace(self.poet, card_id="BG29_813_G")
        state = replace(self.state, board_stats=[golden, self.tare])
        strategy = Strategy(state, self.cards, self.catalog, False)
        self.assertTrue(strategy.protect(golden, (golden, self.tare), ()))
        self.assertEqual(strategy.directions()[0]["title"], "龙 · 诗人留战斗增益")

    def test_only_current_patch_and_sample_scoped_rates_are_used(self):
        payload = {"patch": PATCH, "mode": "solo", "region": "cn", "bracket": "6500+", "scope": "公开样本 6500+",
                   "url": "https://example.com/sample", "start": "2026-11-18", "end": "2026-11-25", "population": 6000,
                   "routes": {"dragon_poet": {"games": 1500, "first": 375, "top4": 1125, "average": 3.5},
                              "beast_lobster": {"games": 2, "first": 2, "top4": 2, "average": 1}}}
        today = date(2026, 11, 28)
        with TemporaryDirectory() as folder:
            path = Path(folder) / "meta-stats.json"
            path.write_text(json.dumps(payload))
            catalog = MetaCatalog.load("37.0.255790", path, today, "cn", "6500+")
            self.assertEqual(catalog.patch, PATCH)
            self.assertEqual(set(catalog.placements), {"dragon_poet"})
            feed = recruit_advice(self.state, self.cards, catalog=catalog)
            self.assertIn("登顶 25%", feed["directions"][0]["stats"])
            self.assertIn("占比 25%", feed["directions"][0]["stats"])
            self.assertEqual(feed["directions"][0]["source_url"], payload["url"])
            self.assertEqual(MetaCatalog.load("37.0.255790", path, today, "eu", "6500+").routes, ())
            self.assertEqual(MetaCatalog.load("37.0.255790", path, today, "cn", "all").routes, ())
            self.assertEqual(MetaCatalog.load("37.0.255790", path, date(2026, 12, 1)).routes, ())
            self.assertEqual(MetaCatalog.load("37.2.256000", path, today).routes, ())
            path.write_text(json.dumps({**payload, "patch": "37.0.2"}))
            self.assertEqual(MetaCatalog.load("37.0.255790", path, today, "cn", "6500+").placements, {})

    def test_mode_metadata_survives_both_sync_streams_and_next_game(self):
        parser = BattlegroundsParser(lambda _: None)
        for mode, expected in (("GT_BATTLEGROUNDS", "solo"), ("GT_BATTLEGROUNDS_DUO", "duos")):
            for line in (
                "D GameState.DebugPrintPower() - CREATE_GAME",
                "D GameState.DebugPrintGame() - BuildNumber=255790",
                f"D GameState.DebugPrintGame() - GameType={mode}",
                "D PowerTaskList.DebugPrintPower() - CREATE_GAME",
                "D PowerTaskList.DebugPrintPower() - GameEntity EntityID=1",
            ):
                parser.consume(line)
            parser.flush()
            self.assertEqual(parser.state.mode, expected)
            self.assertEqual(parser.state.build_number, "255790")


if __name__ == "__main__":
    unittest.main()
