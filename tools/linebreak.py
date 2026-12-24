"""为中文插入引擎能识别的断行点。

引擎只在特定字符处换行，中文没有空格，整段会被当成一个单词。游戏里有两套排版：

* 菜单（无标记的界面文字）：可在 U+0089 处换行，字库里该字形宽度为 0。
* 对话、提示、斯芬克斯之书（带 <…> 标记的文字）：只在空格、换行和 “<” 处换行。
  这里插入不产生可见效果的标记：居中页用 <CNTR>，其余页用 <END CNTR>。
"""
import logging
import re

import jieba

jieba.setLogLevel(logging.ERROR)

SOFT = "\u0089"
NO_START = "，。、！？；：”’）》」』…—·％%~.,!?;:)]"
NO_END = "“‘（《「『([#$"
TOKEN = re.compile(r"<[^<>]*>|\\n|\n")
LATIN = re.compile(r"[0-9A-Za-z®™©./:%()+\-]+|.", re.S)
# 不超过这个长度的一页放得进一行，不需要断行点
SHORT = 12


def load_words(path):
    with open(path, encoding="utf-8") as f:
        for line in f:
            word = line.strip()
            if word and not word.startswith("#"):
                jieba.add_word(word, freq=1000000)


def chunks(run):
    """把一段连续文字切成不可再断的小段，遵守避头尾规则。"""
    out = []
    for word in jieba.cut(run, HMM=False):
        if out:
            prev = out[-1]
            joined = (word[0] in NO_START or prev[-1] in NO_END
                      or (prev[-1].isascii() and word[0].isascii()
                          and prev[-1] != " " and word[0] != " ")
                      or word[0] == " " or prev[-1] == " "
                      or len(prev) == 1)
            if joined:
                out[-1] += word
                continue
        out.append(word)
    # 句末不留单字
    if len(out) > 1 and len(out[-1].rstrip(NO_START)) == 1 and not (
            out[-2][-1] in NO_START):
        out[-2:] = [out[-2] + out[-1]]
    return out


def split_punctuation(text):
    """标记后面的标点单独成段。

    标点留在颜色标记外面，不跟着高亮。引擎允许行尾超出两个标点的宽度，
    标点单独成段才用得上这段余量，和后面的词连在一起就容易整个换到下一行。
    """
    m = re.match(r"[%s]*" % re.escape(NO_START), text)
    return ([m.group()] if m.group() else []) + chunks(text[m.end():])


def visible(text):
    return len(TOKEN.sub("", text))


def menu(text):
    """无标记的菜单文字。"""
    out = []
    for line in re.split(r"(\\n|\n)", text):
        if line in ("\\n", "\n") or len(line) <= SHORT:
            out.append(line)
        else:
            out.append(SOFT.join(chunks(line)))
    return "".join(out)


def tagged(text):
    """带标记的文字，逐页判断当前是否居中。"""
    pages = re.split(r"(<P>)", text)
    out = []
    for page in pages:
        if page == "<P>" or visible(page) <= SHORT:
            out.append(page)
            continue
        centred = False
        parts = re.split(r"(<[^<>]*>)", page)
        for part in parts:
            if part.startswith("<"):
                if part == "<CNTR>":
                    centred = True
                elif part == "<END CNTR>":
                    centred = False
                out.append(part)
            elif part:
                sep = "<CNTR>" if centred else "<END CNTR>"
                out.append(sep.join(split_punctuation(part)))
    return "".join(out)


def plain(text):
    """无标记、但不确定由哪套排版显示的文字：在标点后加空格，两套都能换行。"""
    if len(text) <= SHORT:
        return text
    return re.sub(r"([，。！？；：])(?=[^，。！？；：”）》…])", r"\1 ", text)


def apply(section, text):
    if "<" in text:
        return tagged(text)
    if section == "front_end":
        return menu(text)
    return plain(text)
