"""Versioned hero evidence and comparable cohorts for Battlegrounds."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import date
import json
import math
from pathlib import Path
import re
from urllib.parse import urlparse

from cards_db import CardsDatabase
from meta_strategy import PATCH, START, EXPIRES, BUILDS
from parser import BattlegroundsState


REGIONS = {"cn": "国服", "na": "美服", "eu": "欧服", "ap": "亚服",
           "international": "外服汇总", "unknown": "服务器未标记"}
MODE_NAMES = {"solo": "单排", "duos": "双打"}
HERO_SAMPLE = 30
HERO_RANK_SAMPLE = 500
HERO_RANK_POPULATION = 5_000
IDENTIFIER = re.compile(r"^[A-Za-z0-9_]{1,96}$")


def read_json(path: Path, default=None, limit: int = 4_000_000):
    try:
        with path.open("rb") as file:
            data = file.read(limit + 1)
        if len(data) <= limit:
            return json.loads(data)
    except (OSError, ValueError):
        pass
    return default


@dataclass(frozen=True)
class Cohort:
    ruleset: str
    mode: str
    region: str
    bracket: str

    @property
    def key(self) -> tuple[str, str, str, str]:
        return self.ruleset, self.mode, self.region, self.bracket

    @classmethod
    def parse(cls, value) -> Cohort | None:
        if not isinstance(value, dict):
            return None
        keys = ("ruleset", "mode", "region", "bracket")
        fields = [value.get(key) for key in keys]
        if not all(isinstance(field, str) for field in fields):
            return None
        patch, mode, region, bracket = fields
        if (mode not in MODE_NAMES or region not in REGIONS or not re.fullmatch(r"[a-z0-9_+.-]{1,24}", bracket)
                or not re.fullmatch(r"(?:\d+\.\d+(?:\.\d+)?|build-\d+)", patch)):
            return None
        return cls(*fields)


@dataclass(frozen=True)
class LearningContext:
    region: str = "unknown"
    bracket: str = "all"

    @classmethod
    def load(cls, path: Path) -> LearningContext:
        raw = read_json(path, {})
        if not isinstance(raw, dict):
            return cls()
        region = raw.get("region")
        return cls(region if isinstance(region, str) and region in REGIONS else "unknown",
                   raw.get("bracket") if isinstance(raw.get("bracket"), str)
                   and re.fullmatch(r"[a-z0-9_+.-]{1,24}", raw["bracket"]) else "all")

    def cohort(self, state: BattlegroundsState, day: date) -> Cohort | None:
        if state.mode not in MODE_NAMES or not state.build_number.isdecimal():
            return None
        build = state.build_number
        ruleset = (PATCH if START <= day < EXPIRES and any(candidate.endswith(f".{build}") for candidate in BUILDS)
                   else f"build-{build}")
        return Cohort(ruleset, state.mode, self.region, self.bracket)


def hero_key(card_id: str, cards: CardsDatabase) -> str:
    """A cosmetic skin shares its records with the base hero."""
    base = card_id.split("_SKIN", 1)[0]
    return base if base != card_id and cards.get(base) else card_id


@dataclass(frozen=True)
class HeroRow:
    offered: int | None
    picked: int | None
    places: tuple[int, ...]

    @property
    def games(self) -> int:
        return sum(self.places)

    @property
    def average(self) -> float | None:
        return sum(place * n for place, n in enumerate(self.places, 1)) / self.games if self.games else None

    def estimate(self) -> tuple[float, float]:
        # Weak uniform prior. The reported average and rates still use raw counts.
        counts = [n + 2 for n in self.places]
        count = sum(counts)
        mean = sum(place * n for place, n in enumerate(counts, 1)) / count
        var = sum((place - mean) ** 2 * n for place, n in enumerate(counts, 1)) / count
        return mean, var / count

    def summary(self, drafts: int | None, solo: bool) -> str:
        values = []
        if self.offered is not None and self.offered >= HERO_SAMPLE and drafts:
            values.append(f"出现 {self.offered / drafts:.0%}")
        if self.offered is not None and self.offered >= HERO_SAMPLE and self.picked is not None:
            values.append(f"选取 {self.picked / self.offered:.0%}（{self.offered} 次出现）")
        elif self.offered is not None and self.picked is not None:
            values.append(f"出现 {self.offered} 次，选取 {self.picked} 次")
        if self.games >= HERO_SAMPLE:
            values += [f"登顶 {self.places[0] / self.games:.0%}"]
            cutoff = 4 if solo else 2
            values += [f"{'前四' if solo else '前二'} {sum(self.places[:cutoff]) / self.games:.0%}",
                       f"均名 {self.average:.2f}（{self.games} 局）"]
        elif self.games:
            values.append(f"仅 {self.games} 局有名次")
        return " · ".join(values) or "暂无可统计记录"


@dataclass(frozen=True)
class HeroEvidence:
    cohort: Cohort
    source: str
    updated: date
    rows: dict[str, HeroRow]
    drafts: int | None = None
    placement_scope: str = "tracked"
    url: str = ""

    @classmethod
    def load_all(cls, path: Path, today: date) -> dict[Cohort, HeroEvidence]:
        values = read_json(path, [])
        result = {}
        for value in values[:40] if isinstance(values, list) else []:
            try:
                cohort = Cohort.parse(value.get("cohort"))
                updated = date.fromisoformat(value["updated"])
                source = value["source"].strip()
                link = urlparse(value["url"])
                if (cohort is None or cohort.region == "unknown" or not source or len(source) > 45
                        or not link.hostname or link.scheme != "https" or not 0 <= (today - updated).days <= 14
                        or (cohort.ruleset == PATCH and not START <= updated < EXPIRES)):
                    continue
                drafts = value.get("drafts")
                placement_scope = value.get("placement_scope", "tracked")
                if (drafts is not None and (type(drafts) is not int or drafts <= 0)
                        or placement_scope not in ("tracked", "lobby")):
                    continue
                rows = {}
                length = 8 if cohort.mode == "solo" else 4
                for card_id, item in value["heroes"].items():
                    offered, picked, places = item.get("offered"), item.get("picked"), item.get("places")
                    if (not IDENTIFIER.fullmatch(card_id) or any(x is not None and (type(x) is not int or x < 0)
                                                                for x in (offered, picked))
                            or (drafts is not None and offered is not None and offered > drafts)
                            or (offered is not None and picked is not None and picked > offered)
                            or not isinstance(places, list) or len(places) != length
                            or not all(type(n) is int and 0 <= n <= 1_000_000_000 for n in places)
                            or (placement_scope == "tracked" and picked is not None and sum(places) > picked)):
                        continue
                    rows[card_id] = HeroRow(offered, picked, tuple(places))
                if rows and (cohort not in result or updated > result[cohort].updated):
                    result[cohort] = cls(cohort, source, updated, rows, drafts, placement_scope, value["url"])
            except (AttributeError, KeyError, TypeError, ValueError):
                continue
        return result

    def advice(self, options, cards: CardsDatabase) -> dict:
        names = [cards.get(item.card_id).name if cards.get(item.card_id) else item.name or item.card_id for item in options]
        rows = [self.rows.get(hero_key(item.card_id, cards)) for item in options]
        source = f"{self.source} · {REGIONS[self.cohort.region]} · {MODE_NAMES[self.cohort.mode]} · {self.cohort.ruleset}"
        if self.cohort.bracket != "all":
            source += f" · {self.cohort.bracket}"
        if self.placement_scope == "lobby":
            source += " · 名次含同桌玩家"
        details = [{"name": name, "text": row.summary(self.drafts, self.cohort.mode == "solo")
                    if row else "暂无该英雄数据"} for name, row in zip(names, rows)]
        output = {"goal": "选择英雄", "options": names, "hero_stats": details,
                  "evidence": source, "evidence_url": self.url}
        if (len(rows) > 1 and all(row and row.games >= HERO_RANK_SAMPLE for row in rows)
                and sum(row.games for row in self.rows.values()) >= HERO_RANK_POPULATION):
            estimates = [row.estimate() for row in rows]
            order = sorted(range(len(rows)), key=lambda index: estimates[index][0])
            a, b = (estimates[index] for index in order[:2])
            # Require a meaningful separation given sample dispersion.
            if b[0] - a[0] > max(.15, 1.64 * math.sqrt(a[1] + b[1])):
                first = order[0]
                output["plans"] = [{"kind": "hero_choice", "steps": [f"优先考虑{names[first]}"],
                                    "reason": "同口径样本的校正平均名次更靠前。"}]
                return output
        output["notice"] = "样本不足或候选差距不明确。"
        return output
