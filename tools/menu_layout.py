"""统一菜单工程里的字号与对齐方式。

韩文工程按韩文字体给每个文本框单独设了缩放比例，中文沿用会大小不一。
选中光效的位置在缩放不为 1 时还会偏离文字，见 docs/FORMATS.md。
"""
import re

import elf_file

FORCED = 0x2000
MENU_FONTS = {"HT_Font_FrontEnd", "HT_Font_FrontEnd_Small", "HT_Font_Test"}
CENTRE = 4


def field(data, name, start, end):
    """返回字段取值的起止位置，找不到时返回 None。"""
    label = elf_file.pascal(name)
    at = data.find(label, start, end)
    if at < 0:
        return None
    at += len(label)
    return at, at + 1 + data[at]


def text_of(data, span):
    return data[span[0] + 1:span[1]].decode("latin-1")


def number(text):
    return int(text) if text.lstrip("-").isdigit() else 0


def text_boxes(data):
    """逐个返回文本框的标识，以及选项、对齐和缩放字段的位置。"""
    for m in re.finditer(re.escape(elf_file.pascal("Text")), data):
        name = data[m.end() + 1:m.end() + 1 + data[m.end()]]
        if name and not name.startswith(b"HT_Text"):
            continue
        # 选项字段在文字之前，对齐和缩放在文字之后
        label = elf_file.pascal("Options")
        at = data.rfind(label, max(0, m.start() - 1500), m.start())
        align = field(data, "Options2", m.end(), m.end() + 700)
        scale = field(data, "Forced font scale", m.end(), m.end() + 2500)
        font = field(data, "Text font", m.end(), m.end() + 1500)
        if at < 0 or None in (align, scale, font):
            continue
        at += len(label)
        yield name.decode("latin-1"), (at, at + 1 + data[at]), align, scale, text_of(data, font)


def apply(data, centred=()):
    """菜单字体一律按原始大小显示，centred 里的文字改为水平居中。"""
    edits = {}
    left = set(centred)
    for name, options, align, scale, font in text_boxes(data):
        if font in MENU_FONTS and number(text_of(data, options)) & FORCED:
            edits[scale] = elf_file.pascal("1")
        if name in centred:
            edits[align] = elf_file.pascal(str(number(text_of(data, align)) | CENTRE))
            left.discard(name)
    if left or not edits:
        raise SystemExit(f"菜单工程与预期不符，找不到 {sorted(left) or '缩放设置'}")
    for (start, end), value in sorted(edits.items(), reverse=True):
        data = data[:start] + value + data[end:]
    return data
