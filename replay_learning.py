"""Learn small, validated action preferences from documented public replays."""
from __future__ import annotations

from collections import Counter, defaultdict
import copy
from dataclasses import asdict, dataclass
from datetime import date
from itertools import groupby
import json
import math
from pathlib import Path
import re
import sqlite3
from statistics import NormalDist
from typing import Iterable, Iterator
from urllib.parse import urlparse

from cards_db import CardsDatabase
from hero_evidence import Cohort, HeroEvidence, IDENTIFIER, LearningContext, read_json
from meta_strategy import EXPIRES, MetaCatalog, PATCH, START
from parser import BattlegroundsParser, BattlegroundsState, MinionStats, CARD, ID
from recruit_advisor import RecruitSearch, TRIPLE_REWARDS


KINDS = frozenset(("buy", "play", "sell", "roll", "freeze", "level", "hero", "spell", "buy_spell", "discover"))
MIN_MATCHES = 1_000
MIN_HOLDOUT = 200
MIN_TRAIN_PER_ACTION = 100
MIN_TEST_PER_ACTION = 50
MODEL_REVISION = 3
OPTION = re.compile(r"^option (\d+) type=POWER mainEntity=(.*?) error=(\w+)")
SENT = re.compile(r"selectedOption=(\d+) selectedSubOption=(-?\d+) selectedTarget=(\d+)")
LOG_DAY = re.compile(r"Hearthstone_(\d{4})_(\d{2})_(\d{2})")
BUTTONS = (("DragBuy_Spell", "buy_spell"), ("DragBuy", "buy"), ("DragSell", "sell"),
           ("Reroll_Button", "roll"), ("LockAll_Button", "freeze"), ("TechUp", "level"))


def bucket(state: BattlegroundsState) -> str:
    stage = "early" if state.round <= 4 else "mid" if state.round <= 8 else "late"
    tier = min(state.tavern_tier, 6)
    gold = 0 if (state.gold or 0) < 3 else 1 if (state.gold or 0) < 7 else 2
    board = state.board_stats
    slots = int(len(board) >= 6)
    life = (state.health or 0) + (state.armor or 0)
    health_band = 'unknown' if state.health is None else 'low' if life <= 22 else 'mid' if life <= 34 else 'high'
    strength = sum((item.attack or 0) + (item.health or 0) for item in board) / max(1, tier * len(board))
    strength_band = ('unknown' if any(item.attack is None or item.health is None for item in board)
                     else 'low' if strength < 2 else 'mid' if strength < 5 else 'high')
    return f"{stage}:{tier}:{gold}:{slots}:{health_band}:{strength_band}"


@dataclass(frozen=True)
class Policy:
    offsets: dict[str, dict[str, float]]

    def preference(self, state: BattlegroundsState) -> dict[str, float]:
        return self.offsets.get(bucket(state), {})


def _comparison_counts(games):
    counts = defaultdict(Counter)
    for game in games:
        cutoff = 4 if game["cohort"][1] == "solo" else 2
        top = game["placement"] <= cutoff
        observed = set()
        for row in game["decisions"]:
            action = row["actual"]
            scores = row["scores"]
            leading = sorted(scores, key=scores.get, reverse=True)[:2]
            if len(leading) < 2 or action not in leading or scores[leading[0]] - scores[leading[1]] > .3:
                continue
            key = row["bucket"], *sorted(leading)
            if key in observed:
                continue
            observed.add(key)
            counts[key][action] += 1
            counts[key][(action, "top")] += top
    return counts


def _wilson_bounds(wins: int, n: int, z: float):
    rate = wins / n
    base = 1 + z * z / n
    center = (rate + z * z / (2 * n)) / base
    radius = z * math.sqrt((rate * (1 - rate) + z * z / (4 * n)) / n) / base
    return center - radius, center + radius


def _margin(counts, first, second, minimum, z):
    if min(counts[first], counts[second]) < minimum:
        return 0.
    low, _ = _wilson_bounds(counts[(first, "top")], counts[first], z)
    _, high = _wilson_bounds(counts[(second, "top")], counts[second], z)
    return low - high


def _fits(games: list[dict]) -> tuple[Policy | None, dict]:
    # Score both high and low placements. One observation per lobby and eligible comparison.
    report = {"status": "collecting", "matches": len(games), "required": MIN_MATCHES,
              "actions": sum(len(game["decisions"]) for game in games)}
    ordered = sorted(games, key=lambda game: (game["played"], game["id"]))
    observed = {}
    for game in ordered:
        if game.get("lobby") and game["decisions"] and game["placement"] is not None:
            observed.setdefault(game["lobby"], game)
    unique = list(observed.values())
    report["eligible_matches"] = len(unique)
    if len(unique) < MIN_MATCHES:
        return None, report

    test = []
    for _, day in groupby(reversed(unique), key=lambda game: game["played"]):
        test.extend(day)
        if len(test) >= max(MIN_HOLDOUT, len(unique) // 5):
            break
    train = unique[:len(unique) - len(test)]
    report.update(train_matches=len(train), test_matches=len(test), comparisons=0)
    if len(train) < MIN_MATCHES - MIN_HOLDOUT:
        return None, report

    train_counts, test_counts = _comparison_counts(train), _comparison_counts(test)
    candidates = []
    for key, counts in train_counts.items():
        _, a, b = key
        for first, second in ((a, b), (b, a)):
            if _margin(counts, first, second, MIN_TRAIN_PER_ACTION, 1.96) >= .02:
                candidates.append((key, first, second))

    offsets = defaultdict(dict)
    z = NormalDist().inv_cdf(1 - .05 / (2 * max(1, len(candidates))))
    for key, first, second in candidates:
        margin = _margin(test_counts[key], first, second, MIN_TEST_PER_ACTION, z)
        if margin >= .02:
            group, a, b = key
            offsets[group][f"{a}|{b}"] = round(min(.3, margin) * (1 if first == a else -1), 4)
    report.update(status="validated" if offsets else "baseline",
                  comparisons=sum(len(values) for values in offsets.values()))
    return (Policy(dict(offsets)) if offsets else None), report


class LearningStore:
    """Store public match references and labelled choices, separate from live tracking."""
    def __init__(self, path: Path):
        self.db = sqlite3.connect(path, timeout=4)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS examples (
                id TEXT NOT NULL, cohort TEXT NOT NULL, origin TEXT NOT NULL,
                played TEXT NOT NULL, sequence INTEGER NOT NULL, payload TEXT NOT NULL,
                PRIMARY KEY(id, cohort, origin));
            CREATE TABLE IF NOT EXISTS learning_reports (
                cohort TEXT NOT NULL, origin TEXT NOT NULL, revision INTEGER NOT NULL,
                report TEXT NOT NULL, weights TEXT NOT NULL, PRIMARY KEY(cohort, origin));
        """)

    def close(self):
        self.db.close()

    def learn(self, records: Iterable[dict]) -> None:
        scopes = set()
        comparable = False
        with self.db:
            for record in records:
                key = json.dumps(record["cohort"])
                origin = record["origin"]
                link = urlparse(record.get("url", ""))
                if origin != "reviewed" or link.scheme != "https" or not link.hostname:
                    raise ValueError("Learning accepts documented public replay sources only")
                comparable |= bool(record["decisions"])
                values = (record["id"], key, origin, record["played"], record["sequence"], json.dumps(record))
                prior = self.db.execute("SELECT payload FROM examples WHERE id=? AND cohort=? AND origin=?", values[:3]).fetchone()
                if prior and prior[0] == values[-1]:
                    current = self.db.execute("SELECT revision FROM learning_reports WHERE cohort=? AND origin=?",
                                              (key, origin)).fetchone()
                    if not current or current[0] != MODEL_REVISION:
                        scopes.add((key, origin))
                    continue
                self.db.execute("INSERT OR REPLACE INTO examples VALUES(?,?,?,?,?,?)", values)
                scopes.add((key, origin))
            if not comparable:
                raise ValueError("The source has no comparable pre-action states in completed Battlegrounds games")
            for key, origin in scopes:
                rows = self.db.execute("""
                    SELECT payload FROM examples WHERE cohort=? AND origin=?
                    ORDER BY played DESC, sequence DESC, id DESC LIMIT 20000""", (key, origin)).fetchall()
                games = [json.loads(row[0]) for row in reversed(rows)]
                policy, report = _fits(games)
                report["sources"] = sorted({game["url"] for game in games})
                self.db.execute("INSERT OR REPLACE INTO learning_reports VALUES(?,?,?,?,?)",
                                (key, origin, MODEL_REVISION, json.dumps(report),
                                 json.dumps(policy.offsets if policy else {})))

    def snapshot(self):
        models, reports = {}, []
        for key, origin, report, weights in self.db.execute("""
            SELECT cohort,origin,report,weights FROM learning_reports WHERE revision=? AND origin='reviewed'""",
                                                           (MODEL_REVISION,)):
            cohort = Cohort(*json.loads(key))
            summary, offsets = json.loads(report), json.loads(weights)
            reports.append({**asdict(cohort), "origin": origin, **summary})
            if offsets:
                models[cohort] = Policy(offsets)
        return models, reports


def _kind(reference: str, state: BattlegroundsState) -> str:
    item_id, card = ID.search(reference), CARD.search(reference)
    entity = state.entities.get(item_id[1]) if item_id else None
    card_id = card[1] if card else entity.card_id if entity else ""
    for token, kind in BUTTONS:
        if token in card_id:
            return kind
    if not entity:
        return ""
    if any(item.entity_id == entity.entity_id for item in state.shop_stats):
        return "buy"
    if any(item.entity_id == entity.entity_id for item in state.shop_spells):
        return "buy_spell"
    if entity.controller == state.local_player:
        if entity.zone == "HAND":
            if entity.card_id in TRIPLE_REWARDS:
                return "discover"
            return "play" if entity.is_minion else "spell"
        if entity.tags.get("CARDTYPE") in {"HERO_POWER", "10"}:
            return "hero"
    return ""


def replay_day(path: Path) -> date:
    match = LOG_DAY.search(path.parent.name)
    if match:
        try:
            return date(*(int(part) for part in match.groups()))
        except ValueError:
            pass
    return date.today()


def public_log_replays(path: Path, cards: CardsDatabase, context: LearningContext,
                       source: str, played: date | None = None) -> list[dict]:
    """Use the last visible synced state before a documented public replay action."""
    link = urlparse(source)
    if link.scheme != "https" or not link.hostname or context.region == "unknown":
        raise ValueError("A public HTTPS source and known server region are required")
    day = played or replay_day(path)
    if day > date.today():
        raise ValueError("Replay date cannot be in the future")
    candidates = defaultdict(list)
    finished = {}
    options = {}

    def observe(state: BattlegroundsState) -> None:
        if not state.game_id or not state.mode:
            return
        if state.result in {"LOST", "WON"}:
            scope = context.cohort(state, day)
            if scope:
                finished[state.game_id] = (scope, state.placement)

    parser = BattlegroundsParser(observe, publish_interval=1.)
    parser.begin_stream(path)
    with path.open(encoding="utf-8", errors="replace") as log:
        for line in log:
            if "GameState.DebugPrintOptions() - " in line:
                payload = line.split("() - ", 1)[1].strip()
                if payload.startswith("id="):
                    options.clear()
                elif option := OPTION.match(payload):
                    if option[3] == "NONE":
                        options[option[1]] = option[2]
                continue
            if "GameState.SendOption() - " in line:
                sent = SENT.search(line)
                parser.flush()
                state = parser.state
                if (not sent or sent[2] != "-1" or sent[1] not in options or not state.game_id
                        or not state.active or state.in_combat or state.choice or not state.shop_verified
                        or not state.shopping_open or state.log_capped or state.special_shop or state.gold is None
                        or len(candidates[state.game_id]) >= 160):
                    continue
                actual = _kind(options[sent[1]], state)
                if actual in KINDS:
                    snapshot = copy.copy(state)
                    snapshot.entities = {}
                    candidates[state.game_id].append((copy.deepcopy(snapshot), actual))
                continue
            if "CREATE_GAME" in line:
                options.clear()
            parser.consume(line)
    parser.flush()
    result = []
    for sequence, (id_, (scope, placement)) in enumerate(finished.items()):
        decisions = []
        maximum = 8 if scope.mode == "solo" else 4
        for state, actual in candidates[id_]:
            search = RecruitSearch(state, cards, None, MetaCatalog())
            if search.danger:
                continue
            scores = search.action_scores()
            if len(scores) >= 2 and actual in scores:
                decisions.append({"bucket": bucket(state), "scores": scores, "actual": actual})
        result.append({"id": id_, "cohort": scope.key, "origin": "reviewed", "played": day.isoformat(),
                       "sequence": sequence, "url": source,
                       "placement": placement if type(placement) is int and 1 <= placement <= maximum else None,
                       "decisions": decisions})
    return result


def _reviewed_state(raw: dict, scope: Cohort, cards: CardsDatabase) -> BattlegroundsState:
    def checked_int(value, low, high):
        if type(value) is not int or not low <= value <= high:
            raise ValueError("Invalid or incomplete pre-action state")
        return value

    def minions(key, limit):
        rows = raw[key]
        if not isinstance(rows, list) or len(rows) > limit:
            raise ValueError(f"Invalid {key} in reviewed state")
        result = []
        for index, item in enumerate(rows):
            card = cards.get(item["id"])
            if not card or card.card_type != "MINION":
                raise ValueError(f"Unknown minion in reviewed {key}")
            attack = checked_int(item["attack"], 0, 10**10)
            health = checked_int(item["health"], 1, 10**10)
            mechanics = item.get("keywords", [])
            if not isinstance(mechanics, list) or not all(isinstance(token, str) and IDENTIFIER.fullmatch(token)
                                                          for token in mechanics[:20]):
                raise ValueError("Invalid reviewed minion keywords")
            result.append(MinionStats(f"{key}{index}", card.card_id, card.name, attack, health, health,
                                      tuple(mechanics[:20])))
        return result

    known_costs = {"Buy", "Upgrade", "Refresh", "Freeze"}
    costs = {key: checked_int(value, 0, 50) for key, value in raw["costs"].items() if key in known_costs}
    board, shop, hand = minions("board", 7), minions("shop", 12), minions("hand", 10)
    return BattlegroundsState(active=True, mode=scope.mode, local_player="observed", shop_verified=True,
                               round=checked_int(raw["round"], 1, 80), tavern_tier=checked_int(raw["tier"], 1, 7),
                               gold=checked_int(raw["gold"], 0, 80), health=checked_int(raw["health"], 1, 150),
                               armor=checked_int(raw["armor"], 0, 150), action_costs=costs, board_stats=board,
                               shop_stats=shop, hand_stats=hand,
                               hand_size=checked_int(raw.get("hand_size", len(hand)), len(hand), 10),
                               playable_minions={item.entity_id for item in hand})


def _match_objects(path: Path):
    if path.suffix.lower() in {".jsonl", ".ndjson"}:
        with path.open(encoding="utf-8") as stream:
            for line in iter(lambda: stream.readline(1_000_001), ""):
                if len(line) > 1_000_000:
                    raise ValueError("Replay row exceeds 1,000,000 characters")
                if line.strip():
                    yield json.loads(line)
        return
    source = read_json(path, limit=12_000_000)
    if not isinstance(source, list) or not 1 <= len(source) <= 500:
        raise ValueError("Use newline-delimited JSON for batches larger than 500 replays")
    yield from source


def reviewed_replays(path: Path, cards: CardsDatabase) -> Iterator[dict]:
    """Import documented match records, recomputing choices from observed pre-action states."""
    catalog = MetaCatalog()
    for game in _match_objects(path):
        try:
            scope = Cohort.parse(game["cohort"])
            match_id = game["id"]
            lobby = game.get("lobby", "")
            played = date.fromisoformat(game["played"])
            link = urlparse(game["url"])
            placement = game["placement"]
            sequence = game.get("sequence", 0)
            if (not scope or scope.region == "unknown" or not IDENTIFIER.fullmatch(match_id)
                    or (lobby and not IDENTIFIER.fullmatch(lobby))
                    or played > date.today() or link.scheme != "https" or not link.hostname
                    or (scope.ruleset == PATCH and not START <= played < EXPIRES)
                    or type(sequence) is not int or not 0 <= sequence <= 10000
                    or type(placement) is not int or not 1 <= placement <= (8 if scope.mode == "solo" else 4)):
                raise ValueError("Invalid scope, result, date or provenance")
            decisions = []
            for row in game["decisions"][:160]:
                actual = row["actual"]
                if actual not in KINDS:
                    raise ValueError("Unknown action in reviewed replay")
                state = _reviewed_state(row["state"], scope, cards)
                search = RecruitSearch(state, cards, None, catalog)
                if search.danger:
                    continue
                scores = search.action_scores()
                if len(scores) >= 2 and actual in scores:
                    decisions.append({"bucket": bucket(state), "actual": actual, "scores": scores})
            yield {"id": match_id, "lobby": lobby, "cohort": scope.key, "origin": "reviewed",
                   "played": played.isoformat(), "sequence": sequence,
                   "placement": placement, "url": game["url"], "decisions": decisions}
        except (AttributeError, KeyError, TypeError) as exc:
            raise ValueError("Invalid reviewed replay") from exc


def learning_status(data_dir: Path) -> dict:
    snapshot = LearningSnapshot.load(data_dir)
    hero_sources = [{**asdict(cohort), "source": evidence.source, "updated": evidence.updated.isoformat(),
                     "heroes": len(evidence.rows), "drafts": evidence.drafts, "url": evidence.url}
                    for cohort, evidence in snapshot.public.items()]
    return {"hero_sources": hero_sources, "learning": snapshot.reports}


@dataclass(frozen=True)
class LearningSnapshot:
    context: LearningContext
    models: dict
    reports: list
    public: dict

    @classmethod
    def load(cls, data_dir: Path) -> LearningSnapshot:
        path = data_dir / "replay-learning.sqlite3"
        models, reports = {}, []
        if path.is_file():
            store = LearningStore(path)
            try:
                models, reports = store.snapshot()
            finally:
                store.close()
        return cls(LearningContext.load(data_dir / "learning-context.json"), models, reports,
                   HeroEvidence.load_all(data_dir / "hero-stats.json", date.today()))

    def live_cohort(self, state: BattlegroundsState) -> Cohort | None:
        return self.context.cohort(state, date.today())

    def hero_advice(self, state: BattlegroundsState, cards: CardsDatabase) -> dict | None:
        if (not state.choice or state.choice.kind != "MULLIGAN" or not state.choice.options
                or state.in_combat or state.result or state.log_capped):
            return None
        cohort = self.live_cohort(state)
        public = self.public.get(cohort)
        if public and 0 <= (date.today() - public.updated).days <= 14:
            return public.advice(state.choice.options, cards)
        return None

    def active_model(self, state: BattlegroundsState) -> Policy | None:
        cohort = self.live_cohort(state)
        return self.models.get(cohort)
