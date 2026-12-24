"""文本标记的缩写、拆分与校验。

译文文件里用缩写代替常见的长标记，构建时再展开。
"""
import collections
import hashlib
import re

ALIASES = [
    ("{PHN}", "<P><ES HT_Text_ES_S_HelpText><N><CNTR>"),
    ("{PH}", "<P><ES HT_Text_ES_S_HelpText><CNTR>"),
    ("{BP}", "<ES HT_Text_ES_E_BOSStd><P><ES HT_Text_ES_S_BOSStd>"),
    ("{YN}", "<N>  <B 1> 是<N>  <B 2> 否"),
    ("{NY}", "<N>  <B 2> 否<N>  <B 1> 是"),
    ("{MN}", "<IS HT_Objective_MonsterNameHolder>"),
    ("{S}", "<SO HT_Objective_Shop_Price>"),
    # 居中文字右侧的留白，用来左移文字
    ("{pad}", "\u3000\u2002"),
    ("{g}", "<FC 0,128,0>"),
    ("{o}", "<FC 128,64,0>"),
    ("{/}", "<END FC>"),
]

TAG = re.compile(r"<[^<>]*>")
_PREFIX = re.compile(
    r"^(?:<ES HT_Text_ES_S_\w+>|<N>|<CNTR>|<EFF>|<EPO>|<DHP>|<DP>|<END TT>| )+")
_SUFFIX = re.compile(r"(?:<ES HT_Text_ES_E_\w+>|<E>|<N>|<W \d+>| )+$")


def expand(text):
    for short, full in ALIASES:
        text = text.replace(short, full)
    return text


def split(source):
    """把原文拆成（开头标记，正文，结尾标记），译文只覆盖正文。"""
    m = _PREFIX.match(source)
    head = m.group() if m else ""
    body = source[len(head):]
    m = _SUFFIX.search(body)
    tail = m.group() if m else ""
    if tail:
        body = body[:-len(tail)]
    return head, body, tail


def digest(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:16]


def tag_counts(text):
    found = (re.sub(r",\s+", ",", t) for t in TAG.findall(text))
    return collections.Counter(found)


def tag_errors(source, target):
    """译文的标记必须与原文一致，只允许减少换行标记 <N>。"""
    a, b = tag_counts(source), tag_counts(target)
    errors = []
    if b.pop("<N>", 0) > a.pop("<N>", 0):
        errors.append("换行标记多于原文")
    if a != b:
        errors.append(f"缺少 {dict(a - b)}，多出 {dict(b - a)}")
    if "{" in target or "}" in target:
        errors.append("存在未知缩写")
    return errors
