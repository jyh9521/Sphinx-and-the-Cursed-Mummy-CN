"""读写 EuroLand 工程文件（.elf）里的字体对象与贴图对象。

只覆盖汉化需要的字段，格式说明见 docs/FORMATS.md。
"""
import re
import struct

import numpy as np
from PIL import Image

FONT_TAG = b"\x0c\x00\x09\x00\x01\x00"
TEXTURE_TAG = b"\x15\x00\x09\x00\x01\x00"
COMPRESSED = 2


def u32(data, at):
    return struct.unpack_from("<I", data, at)[0]


def pascal(text):
    raw = text.encode("latin-1")
    if len(raw) < 255:
        return bytes([len(raw)]) + raw
    return b"\xff" + struct.pack("<H", len(raw)) + raw


def read_pascal(data, at):
    size = data[at]
    at += 1
    if size == 255:
        size = struct.unpack_from("<H", data, at)[0]
        at += 2
    return data[at:at + size].decode("latin-1"), at + size


def replace_once(data, old, new, start=0):
    at = data.find(old, start)
    if at < 0:
        raise SystemExit(f"工程文件里找不到 {old!r}，版本可能不受支持")
    return data[:at] + new + data[at + len(old):]


def find_object(data, tag, name):
    at = data.find(tag + pascal(name))
    if at < 0:
        raise SystemExit(f"工程文件里找不到对象 {name}")
    return at


class Texture:
    def __init__(self, data, name):
        self.start = find_object(data, TEXTURE_TAG, name)
        for m in re.finditer(rb"\x01\x00\x02\x00\x00\x00", data[self.start:self.start + 800]):
            at = self.start + m.end()
            w, h, count = struct.unpack_from("<3I", data, at)
            if 0 < w <= 8192 and w * h == count:
                break
        else:
            raise SystemExit(f"无法解析贴图 {name}")
        self.header, self.pixels, self.end = at, at + 12, at + 12 + count * 4
        self.size = (w, h)
        self.bgra = np.frombuffer(data, np.uint8, count * 4, self.pixels).reshape(h, w, 4)


def set_pixels(data, name, bgra):
    """替换带 256 色副本的贴图，尺寸和导出设置不变。

    这类贴图在真彩像素后面还有调色板和索引图，导出时用的是后者，两份要一起改。
    """
    tex = Texture(data, name)
    w, h = tex.size
    if bgra.shape[:2] != (h, w):
        raise SystemExit(f"贴图 {name} 的尺寸与原图不同")
    palette = tex.end + 6
    index = palette + 1024 + 18
    mark = b"\x01\x00\x02\x00\x00\x00" + struct.pack("<3I", w, h, w * h)
    if data[palette + 1024:index] != mark:
        raise SystemExit(f"贴图 {name} 没有 256 色副本")
    small = Image.fromarray(bgra[..., :3].copy(), "RGB").quantize(256)
    colours = np.full((256, 4), 255, np.uint8)
    used = np.array(small.getpalette("RGB"), np.uint8).reshape(-1, 3)
    # 真彩像素按 BGR 存放，调色板按 RGB 存放
    colours[:len(used), :3] = used[:, ::-1]
    return b"".join([data[:tex.pixels], bgra.tobytes(), data[tex.end:palette], colours.tobytes(),
                     mark, small.tobytes(), data[index + w * h:]])


def set_texture(data, name, bgra):
    """替换贴图像素与导出格式，并取消导出时的强制缩小。"""
    tex = Texture(data, name)
    h, w = bgra.shape[:2]
    tail = bytearray(data[tex.end:tex.end + 1000])
    # 第 3 个平台块是 PC，末尾两个字段是导出尺寸，ffffffff 表示保持原尺寸
    m = re.search(rb"\x03\x00[\x00\x04]\x00{5}\x00\x00\x01\x00.{2}\x00\x00[\x01\x02]\x00\x00\x00\xff{4}", bytes(tail), re.S)
    if not m:
        raise SystemExit(f"贴图 {name} 缺少 PC 导出设置")
    # 英文字库在这里多一个标志 4，前一块末尾还有两个标志（7 和 1），不清零就不会压缩
    tail[m.start() + 2] = tail[m.start() - 30] = tail[m.start() - 20] = 0
    tail[m.end():m.end() + 8] = b"\xff" * 8
    tail[m.end() - 8:m.end() - 4] = struct.pack("<I", COMPRESSED)
    # 标志位 0x80 会把透明度压成 1 位，使字形边缘出现锯齿
    flag = re.search(rb"[\x20\x40\xc0]\x00{5}\xff{3}\x00", bytes(tail))
    if not flag:
        raise SystemExit(f"贴图 {name} 缺少透明度设置")
    tail[flag.start()] = 0x40
    return b"".join([data[:tex.header], struct.pack("<3I", w, h, w * h),
                     bgra.tobytes(), bytes(tail), data[tex.end + len(tail):]])


class Font:
    def __init__(self, data, name, texture):
        self.start = find_object(data, FONT_TAG, name)
        mark = pascal(texture) + b"\x08\x00\x00\x00\x0c\x00\x00\x00"
        at = data.find(mark, self.start, self.start + 600)
        if at < 0:
            raise SystemExit(f"无法解析字体 {name}")
        self.count = at + len(mark) + 2
        at = self.count + 4
        self.cells = []
        for _ in range(u32(data, self.count)):
            char, _, x, y, w, h = struct.unpack_from("<6I", data, at + 34)
            source, at = read_pascal(data, at + 58)
            at += 4
            self.cells.append((char, x, y, w, h, source))
        self.half = at + 32
        self.unit = self.half + 4 + 2
        _, at = read_pascal(data, self.unit + 4)
        _, at = read_pascal(data, at)
        self.flags = at + 36
        self.range = self.flags + 8
        _, self.after = read_pascal(data, self.range)


def ranges(chars):
    out, chars = [], sorted(chars)
    first = last = chars[0]
    for c in chars[1:] + [None]:
        if c is not None and c == last + 1:
            last = c
            continue
        out.append(str(first) if first == last else f"{first}-{last}")
        first = last = c
    return ", ".join(out)


def set_font(data, name, texture, cells, size):
    """替换字形表。cells 为 [(字符编码, x, y, w, h)]，导出时尺寸减半。

    导出工具从表尾往前读，因此按编码降序写入。
    """
    font = Font(data, name, texture)
    cells = sorted(cells, reverse=True)
    body = [struct.pack("<I", len(cells))]
    for char, x, y, w, h in cells:
        body.append(b"\x03\x00" + bytes(32) + struct.pack("<6I", char, 0, x, y, w, h)
                    + b"\x00" + struct.pack("<I", 0))
    middle = data[font.unit:font.flags]
    return b"".join([
        data[:font.count], *body, bytes(32), struct.pack("<I", 1), b"\x02\x00",
        middle, struct.pack("<2I", 0, 1), pascal(ranges([c[0] for c in cells])),
        struct.pack("<2I", *size), data[font.after + 8:]])
