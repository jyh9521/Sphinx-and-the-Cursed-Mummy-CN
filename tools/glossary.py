"""按名词表核对译文，并生成 docs/GLOSSARY.md。"""
import collections
import csv
import re

SECTIONS = {
    "abydos": "阿拜多斯", "akaria_text": "阿卡利亚", "heliopolis_text": "赫里奥波利斯",
    "luxor": "卢克索", "mummy_text": "木乃伊关卡", "sakkara": "萨卡拉", "uruk": "乌鲁克",
    "main_inv": "物品栏", "main_inv_description": "物品说明", "shop": "商店",
    "bos_artifacts": "斯芬克斯之书", "bos_monster": "斯芬克斯之书", "bos_notes": "斯芬克斯之书",
    "bos_tabs": "斯芬克斯之书", "front_end": "菜单", "context_text": "操作提示",
    "button_text": "操作提示", "pickup_text": "操作提示", "naming_conventions": "操作提示",
    "std_phrase": "菜单", "misc": "通用提示与小游戏",
}
# 原文里的同形词，不是表中的名词
EXCEPT = {
    ("Set", "Hel_Exterior_Athlete_Accept01"),  # 起跑口令
    ("Set", "Hel_Exterior_Obstacle_Start01"),
    ("Set", "Hel_Exterior_Swimmer_Start01"),
    ("Sphinx", "Memcard_NoDirectory"),  # 文件夹名和“本游戏”
    ("Sphinx", "Memcard_NoCard"),
    ("Sphinx", "Memcard_NoSpace_Save"),
}
TAG = re.compile(r"<[^<>]*>|\{[^{}]*\}")


def load(path):
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE))[1:]
    names = collections.Counter(r[0] for r in rows)
    if bad := [r for r in rows if len(r) != 3] + [n for n, c in names.items() if c > 1]:
        raise SystemExit(f"名词表有误：{bad}")
    return [tuple(r) for r in rows]


def plain(text, joint=""):
    return re.sub(r"\s+", " ", TAG.sub(joint, text).replace("\\n", joint))


def matcher(terms):
    """长的名词优先，避免“Uruk”抢走“Castle of Uruk”。"""
    names = sorted((t[0] for t in terms), key=len, reverse=True)
    return re.compile(r"(?<![\w-])(" + "|".join(map(re.escape, names)) + r")(?:e?s)?(?![\w-])")


def check(terms, entries):
    """entries 为 (文本名, 分组, 原文, 译文)。返回 (问题, {名词: {位置: 条数}})。"""
    target = {t[0]: t[1] for t in terms}
    pattern, errors = matcher(terms), []
    places = {t[0]: collections.Counter() for t in terms}
    for key, section, english, chinese in entries:
        found, chinese = set(pattern.findall(plain(english, " "))), plain(chinese)
        for name in sorted(n for n in found if (n, key) not in EXCEPT):
            places[name][SECTIONS[section]] += 1
            if target[name] not in chinese:
                errors.append(f"{key}: “{name}”应译为“{target[name]}”")
        if "—" in chinese:
            errors.append(f"{key}: 译文里有破折号")
    return errors, places


def document(terms, places):
    out = ["# 名词表", "",
           "名词表的源文件是 `locales/zh-CN/glossary.tsv`，本页由 `tools/build.py` 在构建时生成。",
           "构建时会逐条核对：原文出现表中的名词，译文就必须使用对应的译名。",
           "“出现位置”后的数字是条目数。长名词单独计数，例如“Castle of Uruk”不计入“Uruk”。"]
    for kind in dict.fromkeys(t[2] for t in terms):
        out += ["", f"## {kind}", "", "| 原文 | 译名 | 类别 | 出现位置 |", "|---|---|---|---|"]
        for name, chinese, group in terms:
            if group == kind:
                where = "、".join(f"{p} {n}" for p, n in places[name].most_common())
                where = where or "只见于更长的名词"
                out.append(f"| {name} | {chinese} | {kind} | {where} |")
    return "\n".join(out) + "\n"
