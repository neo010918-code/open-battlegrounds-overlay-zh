"""Local JSON bridge for the native AppKit overlay.

The feed is intentionally a private file on the same Mac. It receives parsed
Power.log state, runs the existing conservative combat worker, and never opens a
network listener or sends game data anywhere.
"""
from __future__ import annotations

import copy
import json
import logging
import plistlib
import signal
import sqlite3
import sys
import threading
from dataclasses import replace
from datetime import datetime, timezone
from pathlib import Path

from advisor import recruit_plan, threat_summary
from cards_db import CardsDatabase
from combat import CombatReport, CombatWorker, model_key
from config import HearthstonePaths, discover_installation, ensure_client_logging, ensure_power_logging
from history import HistoryStore
from insights import PositioningWorker, combat_reasons, coverage_inspector, turn_plan
from meta_strategy import MetaCatalog
from native_zh import battle_line, log_status, translator
from parser import BattlegroundsParser, BattlegroundsState, MinionStats, PowerLogTailer
from recruit_advisor import recruit_advice
from replay_learning import LearningSnapshot


class NativeStatePublisher:
    """Atomic local state snapshots consumed by the companion AppKit panel."""
    def __init__(self, path: Path, data_dir: Path, locale: str = "enUS", demo: bool = False,
                 on_prediction=None, client_build: str = "") -> None:
        self.path, self.data_dir, self.locale, self.demo = Path(path), Path(data_dir), locale, demo
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.tr = translator(locale)
        self.client_build = client_build
        self._meta_day = None
        self._meta = MetaCatalog()
        self.learning = None
        self.cards = CardsDatabase(self.data_dir, "enUS" if locale == "zhCN" else locale)
        self.state = BattlegroundsState(stream_status="Starting native overlay feed…")
        self.card_status = "Loading local card reference…"
        self.report: CombatReport | None = None
        self._model_key = ""
        self._closed = False
        self.on_prediction = on_prediction
        self._lock = threading.RLock()
        self._worker = CombatWorker(self._receive_report)
        self._positioning = PositioningWorker(self._receive_positioning, require_full_coverage=True) if locale == "zhCN" else None
        self._position_key = None
        self._position_generation = None
        self.positioning = None
        self._write_locked()

    def _minion(self, minion: MinionStats) -> dict:
        card = self.cards.get(minion.card_id)
        keywords = list(minion.keywords)
        if self.locale == "zhCN":
            keywords = [self.tr(value.replace("_", " ").title()) for value in keywords]
        return {"id": minion.card_id, "name": card.name if card else minion.name or minion.card_id or self.tr("Unknown minion"),
                "attack": minion.attack, "health": minion.health, "keywords": keywords}

    def _opponent(self):
        state = self.state
        captured = state.in_combat and state.combat_round == state.round
        opponent = state.combat_opponent if captured else state.next_opponent
        board = state.opponent_stats.get(opponent, [])
        hero = state.opponent_heroes.get(opponent)
        hero_card = self.cards.get(hero) if hero else None
        name = hero_card.name if hero_card else (self.tr("Opponent {opponent}", opponent=opponent) if opponent else self.tr("Opponent not observed"))
        seen = state.opponent_rounds.get(opponent)
        age = max(0, state.round-seen) if seen is not None else None
        return opponent, board, {"name": name, "seen_round": seen, "age": age,
                                 "board": [self._minion(minion) for minion in board],
                                 "threat": list(threat_summary(board, self.cards, self.tr).signals)}

    def _battle_line(self, message: str) -> str:
        return battle_line(message, self.locale)

    def _report_detail(self, report: CombatReport, age: int | None) -> str:
        if self.locale != "zhCN" or not report.trials:
            return self._battle_line(report.message)
        description = self.tr(
            "Incomplete baseline: unmodelled observed effects are excluded; this result can be biased."
            if report.baseline else "Board-only estimate; hero/trinket/quest/spell effects excluded."
        )
        if age is not None:
            description += self.tr("opponent observation is {age} rounds old.", age=age)
        return description

    def _odds_payload(self, own: list[MinionStats], enemy: list[MinionStats], age: int | None) -> dict:
        if not own:
            return {"state": "waiting", "title": self.tr("Win chance awaiting your board"),
                    "detail": self.tr("Need observed friendly minions before an estimate can run."),
                    "modelled": [], "blockers": []}
        if not enemy:
            return {"state": "waiting", "title": self.tr("Win chance awaiting opponent"),
                    "detail": self.tr("Need a last-observed opponent board before an estimate can run."),
                    "modelled": [], "blockers": []}
        report = self.report
        if report is None or report.key != self._model_key:
            return {"state": "calculating", "title": self.tr("Calculating hypothetical win chance…"),
                    "detail": self.tr("Observed boards only; a quick result is refined in the background."),
                    "modelled": [], "blockers": []}
        if report.trials:
            return {"state": "ready", "title": self.tr("Incomplete baseline win chance") if report.baseline else self.tr("Hypothetical win chance"), "detail": self._report_detail(report, age),
                    "win": report.win, "loss": report.loss, "tie": report.tie,
                    "first_attacker": self._battle_line(report.first_attacker),
                    "modelled": [self._battle_line(line) for line in report.modelled],
                    "blockers": [self._battle_line(line) for line in report.blockers], "baseline": report.baseline,
                    "dealt": list(report.dealt) if report.dealt else None,
                    "received": list(report.received) if report.received else None,
                    "interval": list(report.interval) if report.interval else None,
                    "sample_error": report.sample_error, "confidence": self.tr(report.confidence),
                    "scenario": list(report.scenario) if report.scenario else None,
                    "scenario_detail": self._battle_line(report.scenario_detail), "stage": report.stage}
        return {"state": "unavailable", "title": self.tr("Win chance unavailable"), "detail": self._report_detail(report, age),
                "modelled": [self._battle_line(line) for line in report.modelled], "blockers": [self._battle_line(line) for line in report.blockers]}

    def _position_payload(self) -> dict:
        result = self.positioning
        if result is None:
            return {}
        base = result.current.win + .5 * result.current.tie
        improved = result.best.win + .5 * result.best.tie
        # Ignore minor movement in the estimate and near-equivalent orders.
        if result.best.order == result.current.order or improved - base < .10:
            return {}
        board = {item.entity_id: item for item in self.state.board_stats}
        if not all(entity_id in board for entity_id in result.best.order):
            return {}
        return {"order": [self._minion(board[entity_id])["name"] for entity_id in result.best.order],
                "reason": "按从左到右排列。对比了最近见过的对手场面，结果会随对手换牌或调整站位而变。",
                "base": base, "estimate": improved}

    def _payload_locked(self) -> dict:
        state = self.state
        day = datetime.now(timezone.utc).date()
        if self.locale == "zhCN" and self._meta_day != day:
            self._meta_day = day
            context = self.learning.context if self.learning else None
            self._meta = MetaCatalog.load(self.client_build, self.data_dir / "meta-stats.json", day,
                                          context.region if context else "unknown", context.bracket if context else "all")
        captured = state.in_combat and state.combat_round == state.round
        own = state.combat_board if captured else state.board_stats
        _, enemy, opponent = self._opponent()
        phase = "combat" if state.in_combat else "recruit" if state.active else "waiting"
        status = log_status(self.card_status if "Loading" in self.card_status else state.stream_status, self.locale)
        issue = (log_status(state.stream_status, self.locale)
                 if state.log_capped or state.stream_status.startswith(("Log access denied", "Log read error", "Parser error"))
                 else "")
        advisor = {}
        if self.locale == "zhCN":
            model = self.learning.active_model(state) if self.learning else None
            hero_advice = self.learning.hero_advice(state, self.cards) if self.learning else None
            advisor = hero_advice or recruit_advice(
                state, self.cards, self.report, self._meta, model.preference(state) if model else None,
            )
            if model and advisor.get("plans") and advisor["plans"][0].get("study_adjusted"):
                advisor["evidence"] = "公开批量对局校准"
        return {"schema": 1, "demo": self.demo, "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "phase": phase, "round": state.round, "tier": state.tavern_tier if state.local_player else None,
                "gold": state.gold, "health": state.health, "armor": state.armor,
                "status": status, "tracking_issue": issue,
                "board": [self._minion(minion) for minion in own],
                "opponent": opponent, "odds": self._odds_payload(own, enemy, opponent["age"]),
                "recruit_plan": recruit_plan(state, self.cards, self.tr, shop_first=self.locale == "zhCN") if phase == "recruit" else [],
                "advisor": advisor,
                "learning": [{key: value for key, value in report.items() if key != "sources"}
                             for report in self.learning.reports] if self.learning else [],
                "positioning": self._position_payload(),
                "turn_plan": turn_plan(state, self.cards) if phase == "recruit" else [],
                "combat_factors": combat_reasons(own, enemy, self.report, self.cards, self.tr) if phase == "combat" else [],
                "coverage": coverage_inspector(own + enemy, self.cards)}

    def _write_locked(self) -> None:
        if self._closed:
            return
        temporary = self.path.with_suffix(self.path.suffix + ".tmp")
        temporary.write_text(json.dumps(self._payload_locked(), ensure_ascii=False), encoding="utf-8")
        temporary.replace(self.path)

    def _schedule_locked(self) -> None:
        state = self.state
        captured = state.in_combat and state.combat_round == state.round
        opponent = state.combat_opponent if captured else state.next_opponent
        own = state.combat_board if captured else state.board_stats
        enemy = state.opponent_stats.get(opponent, [])
        tiers = (state.tavern_tier, state.opponent_tiers.get(opponent))
        seen = state.opponent_rounds.get(opponent)
        age = max(0, state.round-seen) if seen is not None else 0
        key = model_key(own, enemy, self.cards, tiers, True, age, True)
        if key != self._model_key:
            self._model_key, self.report = key, None
            # Empty boards cannot yield odds. Do not let a waiting-state task sit
            # ahead of the first revealed combat board in the one-item worker.
            if own and enemy:
                self._worker.submit(own, enemy, self.cards, tiers, True, age, True)
        can_position = (self._positioning and state.active and not state.in_combat and not state.choice
                        and not state.special_shop and not state.log_capped
                        and len(own) >= 2 and enemy and seen is not None and age <= 2)
        position_key = key if can_position else None
        if position_key != self._position_key:
            self._position_key = position_key
            self.positioning = None
            self._position_generation = (
                self._positioning.submit(own, enemy, self.cards, tiers, age) if position_key else None
            )

    def publish(self, state: BattlegroundsState) -> None:
        with self._lock:
            self.state = copy.deepcopy(state)
            self._schedule_locked()
            self._write_locked()

    def publish_cards(self, cards: CardsDatabase, message: str) -> None:
        with self._lock:
            self.cards, self.card_status = cards, message
            self._schedule_locked()
            self._write_locked()

    def publish_learning(self, snapshot: LearningSnapshot) -> None:
        with self._lock:
            if not self._closed:
                self.learning = snapshot
                self._meta_day = None
                self._write_locked()

    def _receive_report(self, report: CombatReport) -> None:
        with self._lock:
            if not self._closed and report.key == self._model_key:
                self.report = report
                if report.trials and report.stage == "refined" and self.on_prediction:
                    self.on_prediction(copy.deepcopy(self.state), report)
                self._write_locked()

    def _receive_positioning(self, generation, result) -> None:
        with self._lock:
            if not self._closed and generation == self._position_generation:
                self.positioning = result
                self._write_locked()

    def close(self) -> None:
        with self._lock:
            self._closed = True
        self._worker.close()
        if self._positioning:
            self._positioning.close()


def run_native_feed(args, data_dir: Path) -> None:
    """Run a non-GUI local tracker backend until the AppKit host terminates it."""
    paths = HearthstonePaths.current()
    build = ""
    if not args.demo and args.log is None:
        for notice in ensure_power_logging(paths):
            logging.info(notice)
        if sys.platform == "darwin":
            installation = discover_installation()
            if installation and (installation / "Hearthstone.app/Contents/Info.plist").is_file():
                logging.info(ensure_client_logging(installation))
                try:
                    with (installation / "Hearthstone.app/Contents/Info.plist").open("rb") as file:
                        build = str(plistlib.load(file).get("CFBundleVersion", ""))
                except (OSError, ValueError, plistlib.InvalidFileException):
                    logging.info("Unable to read Hearthstone build for version-specific advice")
    output = args.state_file or data_dir / "native_overlay_state.json"
    publisher = NativeStatePublisher(output, data_dir, args.locale, args.demo, client_build=build)
    stopped = threading.Event()

    def request_stop(*_):
        stopped.set()

    previous_term = signal.signal(signal.SIGTERM, request_stop)
    previous_int = signal.signal(signal.SIGINT, request_stop)
    try:
        try:
            history = HistoryStore(":memory:" if args.demo else data_dir / "tracker.sqlite3")
        except (OSError, sqlite3.Error) as exc:
            logging.warning("Persistent history unavailable (%s); using temporary history", exc)
            history = HistoryStore()
        publisher.on_prediction = lambda state, report: history.record_prediction(state, report)
        storage_failed = False
        def refresh_references():
            def modified(name):
                try:
                    stat = (data_dir / name).stat()
                    return stat.st_mtime_ns, stat.st_size
                except OSError:
                    return None

            names = ("learning-context.json", "meta-stats.json", "hero-stats.json", "replay-learning.sqlite3",
                     "replay-learning.sqlite3-wal")
            previous = None
            while not stopped.is_set():
                current = tuple(modified(name) for name in names)
                if current != previous:
                    try:
                        publisher.publish_learning(LearningSnapshot.load(data_dir))
                        previous = current
                    except (OSError, ValueError, sqlite3.Error):
                        logging.exception("Could not refresh the public references")
                stopped.wait(10)

        def publish(state: BattlegroundsState) -> None:
            nonlocal storage_failed
            try:
                history.record(state)
            except sqlite3.Error as exc:
                if not storage_failed:
                    logging.warning("History write failed; native overlay remains live: %s", exc)
                    storage_failed = True
            publisher.publish(state)

        parser = BattlegroundsParser(publish, "1" if args.demo else args.player_id, publish_interval=.1)

        def load_cards() -> None:
            def open_cards(locale: str) -> CardsDatabase:
                cards = CardsDatabase(data_dir, locale)
                count = 0
                try:
                    count = cards.load()
                except (OSError, ValueError, TypeError, KeyError, IndexError):
                    logging.exception("Card cache unreadable for %s", locale)
                if not args.demo and (not count or args.refresh_cards):
                    fresh = CardsDatabase(data_dir, locale)
                    try:
                        fresh.refresh()
                        return fresh
                    except (OSError, ValueError):
                        logging.exception("Card download failed for %s", locale)
                return cards

            # Combat coverage examines English rule text. Join only the display
            # names by card ID so switching languages cannot alter the simulator.
            rules_locale = "enUS" if args.locale == "zhCN" else args.locale
            cards = open_cards(rules_locale)
            if args.locale != rules_locale:
                cards = cards.with_display_names(open_cards(args.locale))
            if args.demo:
                from demo import TRAINING_CARDS
                cards.add([replace(card, name=publisher.tr(card.name)) for card in TRAINING_CARDS])
            publisher.publish_cards(cards, "Local card reference loaded")

        if args.locale == "zhCN" and not args.demo and args.log is None:
            threading.Thread(target=refresh_references, name="native-public-references", daemon=True).start()
        threading.Thread(target=load_cards, name="native-card-reference", daemon=True).start()
        tailer = None
        if args.demo:
            from demo import run_demo
            threading.Thread(target=run_demo, args=(parser, stopped), name="native-demo", daemon=True).start()
        else:
            tailer = PowerLogTailer(args.log or paths.logs_dir, parser.consume, interval=.08,
                                   on_status=parser.set_stream_status, on_stream=parser.begin_stream,
                                   on_idle=parser.flush)
            tailer.start()
        while not stopped.wait(.25):
            pass
    finally:
        stopped.set()
        if 'tailer' in locals() and tailer:
            tailer.stop()
        if 'history' in locals():
            history.close()
        publisher.close()
        signal.signal(signal.SIGTERM, previous_term)
        signal.signal(signal.SIGINT, previous_int)
