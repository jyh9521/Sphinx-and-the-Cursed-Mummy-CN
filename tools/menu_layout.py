"""调整菜单工程里个别文本框的文字、对齐和缩放。

排版以英文原版工程为准，字段含义见 docs/FORMATS.md。
"""
import re
import struct

import elf_file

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
    """逐个返回（文本标识，标识位置，对齐字段位置，缩放字段位置）。"""
    for m in re.finditer(re.escape(elf_file.pascal("Text")), data):
        name = m.end(), m.end() + 1 + data[m.end()]
        text = text_of(data, name)
        if text and not text.startswith("HT_Text"):
            continue
        align = field(data, "Options2", m.end(), m.end() + 700)
        scale = field(data, "Forced font scale", m.end(), m.end() + 2500)
        if align and scale:
            yield text, name, align, scale


def centre(data, old, new):
    """把左对齐的文字换成另一条文本，并改为水平居中。"""
    found = [b for b in text_boxes(data) if b[0] == old]
    if len(found) != 1:
        raise SystemExit(f"菜单工程里 {old} 的数量与预期不符")
    _, name, align, _ = found[0]
    value = elf_file.pascal(str(number(text_of(data, align)) | CENTRE))
    return b"".join([data[:name[0]], elf_file.pascal(new), data[name[1]:align[0]],
                     value, data[align[1]:]])


def shift_highlight(data, script, dx, dy):
    """移动选中光效的中心，单位是文字的宽和高，向右、向上为正。

    引擎把像素换算成光效坐标时比例偏大，光效会偏向文字的右上方，见 docs/FORMATS.md。
    """
    marks = [m.start() for m in re.finditer(re.escape(elf_file.pascal(script)), data)
             if data[m.start() - 4:m.start()] == b"\xff\xff\x01\x00"]
    if len(marks) != 1:
        raise SystemExit(f"菜单工程里光效脚本 {script} 的数量与预期不符")
    start = marks[0] - 2600
    old = struct.pack("<2d", 0.5, 0.5)
    # 光团和火焰各有一个中心，写在脚本名之前
    found = [start + m.start() for m in re.finditer(re.escape(old), data[start:marks[0]])]
    if len(found) != 2:
        raise SystemExit(f"光效脚本 {script} 的内容与预期不符")
    new = struct.pack("<2d", 0.5 + dx, 0.5 + dy)
    for at in found:
        data = data[:at] + new + data[at + len(new):]
    return data


def rescale(data, old, new):
    """中文字库与英文字库的行高不同，按比例改写缩放值。"""
    found = [b[3] for b in text_boxes(data) if text_of(data, b[3]) == old]
    if len(found) != 1:
        raise SystemExit(f"菜单工程里缩放值 {old} 的数量与预期不符")
    start, end = found[0]
    return data[:start] + elf_file.pascal(new) + data[end:]
