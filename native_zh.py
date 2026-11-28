"""Simplified Chinese presentation strings for the native macOS overlay."""
from __future__ import annotations

from functools import partial


KEYWORDS = {
    "Taunt": "嘲讽", "Divine Shield": "圣盾", "Poisonous": "剧毒",
    "Venomous": "烈毒", "Windfury": "风怒", "Mega Windfury": "超级风怒",
    "Reborn": "复生", "Deathrattle": "亡语", "Battlecry": "战吼",
    "Immune": "免疫", "Stealth": "潜行", "Cleave": "横扫",
    "Neutral": "无种族", "All": "全部种族", "Beast": "野兽", "Demon": "恶魔",
    "Dragon": "龙", "Elemental": "元素", "Mech": "机械", "Mechanical": "机械",
    "Murloc": "鱼人", "Naga": "纳迦", "Pirate": "海盗", "Quilboar": "野猪人",
    "Undead": "亡灵", "Aberration": "异种",
}


MESSAGES = {
    **KEYWORDS,
    "Buy": "买牌", "Refresh": "刷新", "Upgrade": "升本", "Hero power": "使用英雄技能",
    "Unknown minion": "未知随从", "Opponent {opponent}": "对手 {opponent}",
    "Opponent not observed": "尚未识别对手",
    "Training hero": "演示英雄", "Training beast": "演示野兽",
    "Training guard": "演示卫士", "Training shield": "演示护盾随从",
    "Starting native overlay feed…": "正在启动日志读取器…",
    "Loading local card reference…": "正在加载卡牌资料…",
    "Win chance awaiting your board": "等待本方场面",
    "Need observed friendly minions before an estimate can run.": "读取到本方随从后才能估算胜率。",
    "Win chance awaiting opponent": "等待对手场面",
    "Need a last-observed opponent board before an estimate can run.": "需要对手最近一次可见的场面才能估算胜率。",
    "Calculating hypothetical win chance…": "正在估算胜率…",
    "Observed boards only; a quick result is refined in the background.": "仅使用已观察的场面，先出快速估算，再细化样本。",
    "Incomplete baseline win chance": "部分机制的胜率估算",
    "Hypothetical win chance": "模拟胜率",
    "Win chance unavailable": "暂无法估算胜率",
    "Odds unavailable": "暂无法估算胜率，请查看下方未覆盖效果。",
    "Superseded simulation": "场面已更新，正在等待新结果。",
    "High": "高", "Medium": "中", "Low": "低", "Unavailable": "暂无",
    "Friendly board attacks first (more minions).": "本方随从更多，本方先攻。",
    "Opponent board attacks first (more minions).": "对手随从更多，对手先攻。",
    "First attacker is a 50/50 random choice (equal minion counts).": "双方随从数相同，各有一半概率先攻。",
    "Sensitivity only: unchanged board versus one extra minion with observed-board median stats; not a hidden-board prediction.": "对比对手维持原场面与增加一个具有中位身材的随从两种情形。",
    "Incomplete baseline: unmodelled observed effects are excluded; this result can be biased.": "估算仅包含已覆盖的机制，排除的效果可能影响结果。",
    "Board-only estimate; hero/trinket/quest/spell effects excluded.": "仅按场上随从估算，未计入英雄技能、饰品、任务和法术。",
    "opponent observation is {age} rounds old.": "对手场面为 {age} 回合前的观察结果。",
    "Vanilla attack order, Taunt, Divine Shield, Poisonous/Venomous, Windfury/Reborn": "基础攻击顺序、嘲讽、圣盾、剧毒、烈毒、风怒和复生",
    "Cleave, Mega Windfury, immunity/untargetability and board positions": "横扫、超级风怒、免疫、无法选中与站位",
    "Observed retained stats / tavern-only effects": "已记录的保留身材与仅酒馆生效的效果",
    "Electric Synthesizer Start of Combat Dragon buffs": "战斗开始时的龙族增益",
    "Runic Arcanist Shiny Ring casts": "战斗中施放戒指法术",
    "Roaring Recruiter Dragon-attack buffs": "龙族攻击力增益",
    "Mummifier Deathrattle Reborn grants": "亡语赋予复生",
    "Hopebringer logged Start of Combat board buff": "日志记录的战斗开始全场增益",
    "Eternal Knight in-combat death increments": "永恒骑士在战斗中死亡后的增长",
    "Humming Bird Beast combat attack aura": "野兽战斗攻击力光环",
    "Thousandth Paper Drake left-most Dragon targeting": "战斗中以最左侧的龙为目标",
    "Fire-forged Evoker Dragon Start of Combat buffs": "战斗开始时的龙族增益",
    "Amber Guardian random other-Dragon shield buffs": "随机使另一条龙获得圣盾",
    "Boom-in-a-Box Start of Combat board damage": "战斗开始时造成全场伤害",
    "Audited fixed-token Deathrattle summon chains": "已覆盖的固定衍生随从亡语召唤",
    "Titus Rivendare repeated Deathrattles": "提图斯·瑞文戴尔重复触发亡语",
    "Bonker Rally Blood-Gem board buffs": "进击触发鲜血宝石全场增益",
    "Razorfen Vineweaver Rally permanent Blood Gems": "进击触发永久鲜血宝石增益",
    "Sanguine Refiner Rally Blood-Gem size increases": "进击提高鲜血宝石的增益数值",
    "Hot-Air Surveyor hand-only Blood-Gem effect excluded from combat": "只作用于手牌的鲜血宝石效果已排除",
    "Incomplete baseline: logged stats and generic combat rules only": "仅覆盖日志身材与通用战斗规则",
    "Need two nonempty, observed boards": "双方都需要有已观察到的随从。",
    "Boards exceed the supported 7-minion limit": "场上随从超过模拟支持的 7 个上限。",
    "Automatic board-only estimate is disabled in Settings": "设置中已关闭自动战斗估算。",
    "missing/invalid current stats": "随从当前身材缺失或无效", "card reference missing": "缺少卡牌资料",
    "not a minion in the card reference": "卡牌资料中的类型并非随从",
    "Blood-Gem size was not logged for this board": "日志里没有记录鲜血宝石的增益数值",
    "card text has unimplemented effects": "卡牌描述包含模拟器尚未覆盖的效果",
    "{attack}/{health} current stats": "当前身材 {attack}/{health}",
    "{delta:+g} raw stat total vs weakest logged slot (effects excluded)": "比场上最低身材 {delta:+g}（仅比较面板数值）",
    "Stats incomplete; score is partial": "身材数据不全，评分仅供参考",
    "Compare with {name} ({attack}/{health}); effects are not compared.": "可与 {name}（{attack}/{health}）比较，评分未计入技能效果。",
    "Shares a tribe with {matches} board minions (+{bonus})": "与场上 {matches} 个随从同种族（+{bonus}）",
    "{copies} matching card IDs already on board/in hand": "场上或手牌已有 {copies} 张同名牌",
    "{keyword} (+{bonus})": "{keyword}（+{bonus}）",
    "Card text unavailable": "暂无卡牌描述",
    "Combat: spending reminders paused.": "战斗中，已暂停金币提示。",
    "Gold has not been logged yet; affordability is unknown.": "等待读取剩余金币。",
    "{gold} gold available · {count}/7 board slots": "可用 {gold} 金币 · 已占 {count}/7 个场上位置",
    "Waiting for logged action costs; no fixed-cost assumptions.": "等待读取操作费用。",
    "affordable; {remaining} gold left": "金币足够，操作后剩 {remaining} 金币",
    "need {missing} more gold": "还差 {missing} 金币",
    "{action}: {cost} gold — {outcome}": "{action}需 {cost} 金币，{outcome}",
    "{first} → {second}: {outcome}": "{first} → {second}，{outcome}",
    "Budget for up to {count} buys, before other spending.": "按当前费用，最多可买 {count} 张。",
    "Remember remaining gold before ending recruit; unused gold normally does not carry over.": "本回合未用完的金币通常不会保留到下回合。",
    "Board full: compare card effects before replacing a slot.": "场上已满，换牌前请比较随从效果。",
    "At least 10 minions in hand; check hand space before buying.": "手牌已有至少 10 个随从，购买前请确认有空位。",
    "Affordability does not prove an action is legal (targets, hand space, or power charges).": "也请确认可用目标、手牌空间和技能剩余次数。",
    "No shop minions observed yet; no buy recommendation.": "尚未读取到商店随从。",
    "Heuristic shop lead: {name} · score {score:g}": "商店优先考虑 {name} · 规则评分 {score:g}",
    "No observed opponent board.": "尚未观察到对手场面。",
    "Observed board total {attack}/{health}.": "观察到的场面总身材 {attack}/{health}。",
    "High-attack threat: {attack} ATK observed.": "观察到 {attack} 攻击力的随从。",
    "Large health wall: {health} HP observed.": "观察到 {health} 生命值的随从。",
    "{keyword} ×{count}.": "{keyword} ×{count}",
    "Visible stats are incomplete; no numeric threat summary.": "可见身材不完整。",
    "Observed board stats · you {own_attack}/{own_health} vs opponent {enemy_attack}/{enemy_health}.": "场面总身材 · 本方 {own_attack}/{own_health}，对手 {enemy_attack}/{enemy_health}。",
    "{keyword} count · you {own} vs opponent {enemy}.": "{keyword}数量 · 本方 {own}，对手 {enemy}。",
    "Conditional damage · deal {dealt} / receive {received}.": "条件伤害 · 获胜造成 {dealt}，落败承受 {received}。",
    "Incomplete baseline: listed effects were excluded, so this is a directional scenario rather than full-rules odds.": "仅模拟已覆盖的机制，结果用作参考。",
    "Waiting for complete observed board stats before explaining combat factors.": "等待读取双方随从身材。",
    "Looking for Power.log…": "正在查找炉石日志…",
    "Logging stopped at size limit — restart Hearthstone.": "日志达到大小上限，请重启炉石传说。",
    "Log access denied — check macOS privacy/file permissions.": "无法读取日志，请检查 macOS 的文件访问权限。",
    "Demo — synthetic training cards; no game config or persistent history writes": "演示模式 · 使用模拟对局",
}


def translate(message: str, *, locale: str = "enUS", **values) -> str:
    template = MESSAGES.get(message, message) if locale == "zhCN" else message
    return template.format(**values) if values else template


def translator(locale: str):
    return partial(translate, locale=locale)


def battle_line(message: str, locale: str) -> str:
    if locale != "zhCN" or not message:
        return message
    if message.startswith("Simulation failed:"):
        return "模拟器遇到错误。"
    name, separator, reason = message.partition(": ")
    if separator and reason in MESSAGES:
        return f"{name}：{translate(reason, locale=locale)}"
    if separator and reason.startswith("unsupported "):
        effects = "、".join(translate(key.replace("_", " ").title(), locale=locale)
                          for key in reason.removeprefix("unsupported ").split(", "))
        return f"{name}：尚未覆盖 {effects}"
    return translate(message, locale=locale)


def log_status(message: str, locale: str) -> str:
    if locale != "zhCN":
        return message
    prefixes = {
        "Connected: ": "已连接本地炉石日志 · ",
        "Waiting for Power.log in ": "等待炉石写入 Power.log",
        "Log read error (retrying): ": "读取日志失败，正在重试。",
        "Parser error: ": "解析日志时遇到错误。",
    }
    for prefix, label in prefixes.items():
        if message.startswith(prefix):
            return label + message[len(prefix):] if prefix == "Connected: " else label
    return translate(message, locale=locale)
