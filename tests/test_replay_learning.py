import json
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cards_db import Card, CardsDatabase
from hero_evidence import Cohort, HeroEvidence
from parser import BattlegroundsParser, BattlegroundsState, MinionStats, ObservedCard
from replay_learning import LearningStore, _fits, bucket, reviewed_replays


class ReplayLearningTests(unittest.TestCase):
    def setUp(self):
        self.scope = Cohort("37.0.3", "solo", "cn", "all")
        self.cards = CardsDatabase()
        self.cards.add([Card("BG_HERO_A", "英雄甲", None, None, None, "", card_type="HERO"),
                        Card("BG_HERO_B", "英雄乙", None, None, None, "", card_type="HERO"),
                        Card("BG_SAMPLE", "测试随从", 1, 2, 3, "Neutral")])

    def test_hero_rates_use_distinct_denominators_and_small_samples_do_not_rank(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "hero-stats.json"
            path.write_text(json.dumps([{
                "cohort": {"ruleset": "37.0.3", "region": "cn", "mode": "solo", "bracket": "all"},
                "source": "示例", "url": "https://example.com/data", "updated": "2026-11-25", "drafts": 10_000,
                "heroes": {"BG_HERO_A": {"offered": 4000, "picked": 2500, "places": [1500, 250, 250, 250, 250, 0, 0, 0]},
                           "BG_HERO_B": {"offered": 4000, "picked": 2500, "places": [0, 0, 0, 0, 250, 250, 500, 1500]}}
            }]))
            day = date(2026, 11, 29)
            catalog = HeroEvidence.load_all(path, day)
            self.assertNotIn(Cohort("37.0.3", "solo", "na", "all"), catalog)
            self.assertNotIn(Cohort("37.2", "solo", "cn", "all"), catalog)
            options = [ObservedCard("1", "BG_HERO_A", ""), ObservedCard("2", "BG_HERO_B", "")]
            advice = catalog[self.scope].advice(options, self.cards)
            self.assertEqual(advice["plans"][0]["steps"], ["优先考虑英雄甲"])
            summary = advice["hero_stats"][0]["text"]
            self.assertIn("出现 40%", summary)
            self.assertIn("选取 62%", summary)
            self.assertIn("登顶 60%", summary)
            self.assertIn("前四 90%", summary)
            self.assertNotIn("plans", catalog[self.scope].advice(options + [ObservedCard("3", "OTHER", "")], self.cards))
            self.assertFalse(HeroEvidence.load_all(path, date(2026, 12, 11)))
            data = json.loads(path.read_text())
            data[0]["placement_scope"] = "lobby"
            data[0]["heroes"]["BG_HERO_A"]["picked"] = 12
            path.write_text(json.dumps(data))
            mixed = HeroEvidence.load_all(path, day)[self.scope]
            self.assertEqual(mixed.rows["BG_HERO_A"].games, 2500)
            self.assertIn("名次含同桌玩家", mixed.advice(options, self.cards)["evidence"])
            data[0]["heroes"]["BG_HERO_B"]["places"] = [0, 0, 0, 0, 5, 5, 10, 30]
            path.write_text(json.dumps(data))
            self.assertNotIn("plans", HeroEvidence.load_all(path, day)[self.scope].advice(options, self.cards))

    def test_policy_requires_independent_lobbies_and_replication_on_later_days(self):
        group = "mid:4:2:0:mid:mid"
        games = []
        for index in range(1200):
            action = "buy" if index % 2 else "level"
            top = (index % 10 < 8) if action == "level" else index % 10 < 4
            row = {"bucket": group, "actual": action, "scores": {"buy": 2.0, "level": 1.9}}
            games.append({"id": f"player-{index}", "lobby": f"lobby-{index}", "cohort": self.scope.key,
                          "played": f"2026-11-{18 + index // 120:02}", "placement": 3 if top else 6,
                          "decisions": [row] * 4})
        self.assertIsNone(_fits(games[:20])[0])
        self.assertIsNone(_fits([games[0]] * 1200)[0])
        self.assertIsNone(_fits([{**game, "played":"2026-11-28"} for game in games])[0])
        policy, report = _fits(games)
        self.assertEqual((report["train_matches"], report["test_matches"]), (960, 240))
        self.assertEqual(report["comparisons"], 1)
        self.assertLess(policy.offsets[group]["buy|level"], 0)
        flipped = [{**game, "placement": 6 if game["placement"] == 3 else 3} for game in games[-240:]]
        self.assertIsNone(_fits(games[:-240] + flipped)[0])

    def test_import_deduplicates_reviewed_replays_and_rejects_personal_matches(self):
        with TemporaryDirectory() as d:
            path = Path(d)
            store = LearningStore(path / "replay-learning.sqlite3")
            game = {"id": "replay", "cohort": self.scope.key, "origin": "reviewed", "played": "2026-11-28",
                    "sequence": 0, "placement": 6, "url": "https://example.com/replay",
                    "decisions": [{"bucket": "mid", "actual": "level", "scores": {"buy": 2.0, "level": 1.9}}]}
            try:
                store.learn([game, game])
                with self.assertRaises(ValueError):
                    store.learn([{**game, "origin": "self"}])
                models, reports = store.snapshot()
                self.assertFalse(models)
                self.assertEqual(len(reports), 1)
                self.assertEqual(reports[0]["matches"], 1)
            finally:
                store.close()

    def test_completed_hero_in_graveyard_retains_placement(self):
        p = BattlegroundsParser(lambda _: None, local_player="4")
        for line in ("GameType=GT_BATTLEGROUNDS", "Player EntityID=8 PlayerID=4", "tag=HERO_ENTITY value=14",
                     "FULL_ENTITY - Creating ID=14 CardID=BG_HERO_A", "tag=CARDTYPE value=HERO",
                     "tag=CONTROLLER value=4", "tag=ZONE value=GRAVEYARD", "tag=PLAYER_LEADERBOARD_PLACE value=6",
                     "TAG_CHANGE Entity=8 tag=PLAYSTATE value=LOST"):
            p.consume(line)
        p.flush()
        self.assertEqual(p.state.placement, 6)

    def test_incomplete_minion_stats_use_separate_strength_bucket(self):
        state = BattlegroundsState(board_stats=[MinionStats("1", "BG_SAMPLE", "", None, 3, 3)])
        self.assertTrue(bucket(state).endswith(":unknown"))

    def test_manual_replay_scored_from_card_ids_in_visible_premove_state(self):
        with TemporaryDirectory() as d:
            path = Path(d) / "public-batch.jsonl"
            sample = {"id": "BG_SAMPLE", "attack": 2, "health": 3}
            case = {"round": 4, "tier": 2, "gold": 3, "health": 30, "armor": 2,
                    "board": [sample], "shop": [sample], "hand": [], "costs": {"Buy": 3, "Upgrade": 3}}
            game = {"id": "video_1", "lobby": "lobby_1", "cohort": {"ruleset": "37.0.3", "region": "cn", "mode": "solo", "bracket": "all"},
                    "played": "2026-11-21", "placement": 2, "url": "https://example.com/replay",
                    "decisions": [{"actual": "level", "state": case}]}
            path.write_text(json.dumps(game) + "\n")
            imported = next(reviewed_replays(path, self.cards))
            self.assertEqual(imported["lobby"], "lobby_1")
            row = imported["decisions"][0]
            self.assertEqual(row["bucket"], "early:2:1:0:mid:mid")
            self.assertEqual(set(row["scores"]), {"level", "buy"})
