"""Patch-scoped, evidence-led composition evaluation for the recruit search."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
import json
from pathlib import Path

from cards_db import CardsDatabase
from parser import BattlegroundsState, MinionStats


@dataclass(frozen=True)
class Route:
    key: str
    name: str
    tribe: str
    core: tuple[str, ...]
    support: tuple[str, ...]
    advice: str
    opens_with: tuple[str, ...] = ()


# Original summaries of card interactions, scoped to the 37.0.3 active pool.
ROUTES = (
    Route("dragon_poet", "龙 · 诗人留战斗增益", "DRAGON",
          ("BG29_813", "BG36_245", "BG36_241"), ("BG21_015", "BG36_242", "BG36_364"),
          "先保留诗人和可留增益的龙，再补战斗群体增益；搭档到手后再换下过渡牌。", ("BG29_813", "BG36_245")),
    Route("beast_lobster", "野兽 · 龙虾亡语", "BEAST",
          ("BG36_202", "BG36_208"), ("BG25_354", "BG36_204"),
          "中期先用龙虾配野兽稳场，六本找逐亡陆行鸟；有触发手段后再补提图斯。", ("BG36_202",)),
    Route("demon_tavern", "恶魔 · 养店吞噬", "DEMON",
          ("BG36_362", "BG34_500", "BG36_762"), ("BGS_004", "BG32_873", "BG33_155"),
          "先攒酒馆增益并留吞噬牌；血量吃紧时用已有大身材保血，慎拿自伤牌。", ("BG36_362", "BG34_500")),
    Route("elemental_azerite", "元素 · 艾泽里特养店", "ELEMENTAL",
          ("BG28_707", "BG36_352"), ("BG35_881", "BG34_858"),
          "先拿艾泽里特，再用便宜的酒馆法术滚养店收益；留下当前能打的元素。", ("BG28_707",)),
    Route("mech_magnetic", "机械 · 磁力成长", "MECHANICAL",
          ("BG36_506", "BG36_851", "BG26_152"), ("BG34_171",),
          "先留能承载磁力的机械；磁力来源到手后再围绕成长牌换场。", ("BG36_506", "BG36_851")),
    Route("undead_reborn", "亡灵 · 复生魅影", "UNDEAD",
          ("BG36_515", "BG25_009"), ("BG25_010", "BG28_309", "BG32_324"),
          "先布置复生和召唤过渡；找到魅影后留一个右侧亡灵承接增益。", ("BG25_009",)),
    Route("pirate_economy", "海盗 · 宝箱经济", "PIRATE",
          ("BG36_523", "BG33_823", "BG36_344"), (),
          "五本可先拿逃兵；高血时用额外资源换上限，血量危险时优先把金币变成场面。", ("BG36_523", "BG33_823")),
    Route("quilboar_choose", "野猪人 · 抉择宝石", "QUILBOAR",
          ("BG31_323", "BG33_885"), (),
          "中期先提升鲜血宝石质量；有抉择来源和铺场后再围绕极速野猪骑士投入。", ("BG33_885",)),
    Route("murloc_hand", "鱼人 · 法术养手牌", "MURLOC",
          ("BG36_703", "BG36_704"), ("BG27_556", "BG32_336", "BG36_701"),
          "低费法术先喂成长核心；用手牌养大随从前，留出手牌位和可补场的过渡牌。", ("BG36_703", "BG36_704")),
)
PATCH = "37.0.3"
BUILDS = {"37.0.255790"}
START = date(2026, 11, 17)
EXPIRES = date(2026, 12, 1)
MIN_GAMES = 50


@dataclass(frozen=True)
class Placement:
    games: int
    first: int
    top4: int
    population: int
    average: float
    scope: str

    @property
    def prior(self) -> float:
        # Cohort popularity and settled placements are weak priors for a live choice.
        shrink = self.games / (self.games + 150)
        quality = (4.5 - self.average) * .24 + (self.first / self.games - .125) * 1.4
        return shrink * max(-.25, min(.4, quality + min(.15, self.games / self.population)))

    def label(self) -> str:
        return (f"{self.scope}，{self.games} 局 · 登顶 {self.first / self.games:.0%}"
                f" · 前四 {self.top4 / self.games:.0%} · 占比 {self.games / self.population:.0%}"
                f" · 平均第 {self.average:.2f}")


@dataclass(frozen=True)
class MetaCatalog:
    patch: str = ""
    routes: tuple[Route, ...] = ()
    placements: dict[str, Placement] | None = None

    @classmethod
    def load(cls, build: str, path: Path, today: date | None = None) -> MetaCatalog:
        today = today or datetime.now(timezone.utc).date()
        if build not in BUILDS or not START <= today < EXPIRES:
            return cls()
        return cls(PATCH, ROUTES, _placements(path, today))

    def for_state(self, state: BattlegroundsState) -> MetaCatalog:
        # These routes and aggregate rankings are for solo only.
        if state.mode != "solo" or (state.build_number
                                    and not any(build.endswith(f".{state.build_number}") for build in BUILDS)):
            return MetaCatalog()
        return self


def _placements(path: Path, today: date) -> dict[str, Placement]:
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
        start = date.fromisoformat(data["start"])
        end = date.fromisoformat(data["end"])
        population = data["population"]
        scope = data["scope"].strip()
        rows = data["routes"]
        if (data["patch"] != PATCH or data["mode"] != "solo" or not START < start <= end < EXPIRES
                or end > today or type(population) is not int or population < MIN_GAMES
                or not scope or len(scope) > 70 or not isinstance(rows, dict)):
            return {}
    except (OSError, ValueError, TypeError, KeyError, AttributeError):
        return {}
    result = {}
    for route in ROUTES:
        row = rows.get(route.key)
        if not isinstance(row, dict):
            continue
        games, first, top4, average = (row.get(key) for key in ("games", "first", "top4", "average"))
        if (all(type(value) is int for value in (games, first, top4)) and MIN_GAMES <= games <= population
                and 0 <= first <= top4 <= games and type(average) in (int, float)):
            minimum = (first + 2 * (top4 - first) + 5 * (games - top4)) / games
            maximum = (first + 4 * (top4 - first) + 8 * (games - top4)) / games
            if minimum - .01 <= average <= maximum + .01:
                result[route.key] = Placement(games, first, top4, population, average, scope)
    return result if sum(row.games for row in result.values()) <= population else {}


class Strategy:
    def __init__(self, state: BattlegroundsState, cards: CardsDatabase, catalog: MetaCatalog, danger: bool):
        self.live = state
        self.cards = cards
        self.catalog = catalog.for_state(state)
        self.placements = self.catalog.placements or {}
        self.danger = danger
        self.weight = .23 if danger else .42 if state.round <= 4 else 1.15 if state.round <= 8 else 1.3
        self.routes = tuple(route for route in self.catalog.routes
                            if all(cards.in_pool(key) for key in route.core))
        self.golden = {card.dbf_id: key for route in self.routes for key in route.core + route.support
                       if (card := cards.get(key)) and card.dbf_id is not None}
        self.initial_core = frozenset(self.key(item) for item in state.board_stats + state.hand_stats)
        if danger:
            self.stage = "保血 · 先补能上场的战力"
        elif state.round <= 4:
            self.stage = "前期过渡 · 场面和金币优先"
        elif state.round <= 8:
            self.stage = "中期找方向 · 核心与转型成本"
        else:
            self.stage = "后期成型 · 补齐联动与上限"

    def key(self, item: MinionStats) -> str:
        card = self.cards.get(item.card_id)
        if card and card.is_golden:
            return self.golden.get(card.render_dbf_id, item.card_id)
        return item.card_id

    def _profile(self, route: Route, board: tuple[str, ...], hand: tuple[str, ...]) -> float:
        played, held = set(board), set(hand)
        owned = played | held
        core = owned.intersection(route.core)
        if not core:
            return 0.
        supports = owned.intersection(route.support)
        crew = sum(route.tribe in card.races for key in board
                   if (card := self.cards.get(key)) is not None)
        bodies = min(4, crew)
        on_board = len(played.intersection(core))
        in_hand = len(core) - on_board
        found_partner = len(core) >= 2
        seeded = bool(self.initial_core.intersection(route.core))
        engine = bool(core.intersection(route.opens_with))
        linked = bool(supports) and (bodies >= 2 or engine)
        fit = ((.78 if seeded or engine else .20) * on_board
               + (.64 if seeded or engine else .10) * in_hand
               + (.16 if seeded or engine else .04) * max(0, bodies - 1)
               + (.48 * min(3, len(supports)) if linked else 0.)
               + (2.12 if found_partner else .88 if linked and engine else 0.)
               + (1.10 if on_board >= 2 else 0.))
        prior = self.placements.get(route.key)
        if prior and (linked or found_partner):
            fit += prior.prior
        return fit

    def value(self, board: tuple[MinionStats, ...], hand: tuple[MinionStats, ...]) -> float:
        if not self.routes:
            return 0.
        cards = tuple(self.key(item) for item in board), tuple(self.key(item) for item in hand)
        return self.weight * max(self._profile(route, *cards) for route in self.routes)

    def active(self, board: tuple[MinionStats, ...], hand: tuple[MinionStats, ...]) -> list[Route]:
        cards = tuple(self.key(item) for item in board), tuple(self.key(item) for item in hand)
        ranked = [(self._profile(route, *cards), route) for route in self.routes]
        return [route for score, route in sorted(ranked, key=lambda row: -row[0]) if score >= .65]

    def protect(self, item: MinionStats, board: tuple[MinionStats, ...], hand: tuple[MinionStats, ...]) -> bool:
        key = self.key(item)
        active = self.active(board, hand)
        return bool(active and key in active[0].core
                    and sum(self.key(other) == key for other in board + hand) == 1)

    def buy_reason(self, item: MinionStats, board: tuple[MinionStats, ...], hand: tuple[MinionStats, ...]) -> str:
        key = self.key(item)
        for route in self.active(board, hand):
            if key in route.core and key not in {self.key(other) for other in board + hand}:
                return f"已有「{route.name}」的配套；这张能补核心，下回合有继续成长的机会。"
        return ""

    def tier_target(self, board: tuple[MinionStats, ...], hand: tuple[MinionStats, ...], tier: int) -> str:
        have = {self.key(item) for item in board + hand}
        for route in self.active(board, hand):
            for key in route.core:
                card = self.cards.get(key)
                if key not in have and card.tier == tier:
                    return card.name
        return ""

    def directions(self) -> list[dict]:
        board, hand = tuple(self.live.board_stats), tuple(self.live.hand_stats)
        played = {self.key(item) for item in board}
        held = {self.key(item) for item in hand}
        shop = {self.key(item) for item in self.live.shop_stats} if self.live.shop_verified else set()
        result = []
        for route in self.active(board, hand)[:2]:
            have = played | held
            core = set(route.core)
            names = lambda keys: "、".join(self.cards.get(key).name for key in route.core if key in keys)
            needed = [self.cards.get(key) for key in route.core if key not in have | shop]
            availability = "、".join(f"{card.name}（{card.tier}本）" for card in needed)
            status = [label + names(keys) for label, keys in (
                ("场上 ", core & played), ("手里 ", (core & held) - played), ("商店 ", (core & shop) - have),
            ) if keys]
            if availability:
                status.append(f"后续找 {availability}")
            placement = self.placements.get(route.key)
            if self.danger:
                advice = "先补能上场的战力，留下已有核心，稳住血量后再追缺件。"
            elif self.live.round <= 4:
                advice = "暂作过渡，等配套核心出现再投入金币。"
            else:
                advice = route.advice
            result.append({"title": route.name, "cards": " · ".join(status), "advice": advice,
                           "stats": placement.label() if placement else ""})
        return result
