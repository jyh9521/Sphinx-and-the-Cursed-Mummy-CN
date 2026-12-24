"""生成中文字形贴图并写入字体工程。"""
import functools
import io
import pathlib

import numpy as np
import xlrd
from fontTools.ttLib import TTFont
from fontTools.ttLib.tables.ttProgram import Program
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import elf_file
import markup

SOFT = 0x89
# 全角标点只保留半格多一点的宽度，避免行内出现大块空白
NARROW = set("，。、；：！？“”‘’（）《》")
# 留白字符按字号的固定比例取宽度
BLANK = {"\u3000": 1.0, "\u2002": 0.5}
GOLD = [(0.0, (255, 236, 160)), (0.45, (250, 178, 58)), (1.0, (204, 98, 24))]
WHITE = [(0.0, (255, 255, 255)), (1.0, (255, 255, 255))]
PALE = [(0.0, (255, 243, 204)), (0.5, (252, 214, 132)), (1.0, (228, 164, 84))]
CREAM = [(0.0, (250, 242, 226)), (1.0, (222, 194, 158))]


def charsets(sheet_path):
    """返回（全部字符，前端界面字符）。"""
    sheet = xlrd.open_workbook(str(sheet_path)).sheet_by_name("Messages")
    marks, sections = sheet.row_values(2), sheet.row_values(1)
    column = marks.index("MARKER_SIMPCHINESE")
    front = [i for i, s in enumerate(sections) if s in ("HT_TextSection01", "HT_TextSection55")]
    base = {chr(c) for c in range(32, 127)} | set("£®™…—·，。、；：！？“”‘’（）《》")
    everything, menu = set(base), set(base)
    for r in range(3, sheet.nrows):
        text = set(markup.TAG.sub("", str(sheet.cell_value(r, column))))
        everything |= text
        if any(str(sheet.cell_value(r, c)) not in ("", "0", "0.0") for c in front):
            menu |= text
    drop = {"\n", "\r", "\t", chr(SOFT)}
    return everything - drop, menu - drop


# 站酷小薇体这两个字漏画了中间“口”的空洞，补画的矩形为（左，下，右，上）
MISSING_HOLES = {"回": (434, 300, 588, 508), "徊": (654, 240, 780, 514)}


def encloses(polygon, points):
    """多边形是否包住全部点。"""
    if (points.min(0) < polygon.min(0)).any() or (points.max(0) > polygon.max(0)).any():
        return False
    x1, y1 = polygon.T
    x2, y2 = np.roll(polygon, -1, 0).T
    for x, y in points:
        cross = (y1 > y) != (y2 > y)
        edge = (x2 - x1)[cross] * (y - y1[cross]) / (y2 - y1)[cross] + x1[cross]
        if (x < edge).sum() % 2 == 0:
            return False
    return True


@functools.lru_cache(None)
def repaired(path):
    """纠正方向相反的轮廓。

    站酷小薇体有少数字的轮廓方向画反了：“回”会填成实心，“吃”加粗时右半边反而变细。
    外轮廓应为顺时针，被包住的内轮廓应为逆时针。
    """
    font = TTFont(str(path))
    if "fvar" in font or "glyf" not in font:
        return pathlib.Path(path).read_bytes()
    table, cmap = font["glyf"], font.getBestCmap()
    if pathlib.Path(path).name.startswith("ZCOOLXiaoWei"):
        for char, (left, bottom, right, top) in MISSING_HOLES.items():
            glyph = table[cmap[ord(char)]]
            glyph.coordinates.extend([(left, bottom), (right, bottom), (right, top), (left, top)])
            glyph.flags.extend([1] * 4)
            glyph.endPtsOfContours.append(len(glyph.coordinates) - 1)
            glyph.numberOfContours += 1
    for name in {n for code, n in cmap.items() if 0x4E00 <= code <= 0x9FFF}:
        glyph = table[name]
        if glyph.numberOfContours <= 0:
            continue
        starts = [0] + [end + 1 for end in glyph.endPtsOfContours]
        spans = [slice(a, b) for a, b in zip(starts, starts[1:])]
        points = np.array(glyph.coordinates, float)
        shapes = [points[s] for s in spans]
        areas = [np.sum(p[:, 0] * np.roll(p[:, 1], -1) - np.roll(p[:, 0], -1) * p[:, 1]) / 2 for p in shapes]
        for i, span in enumerate(spans):
            depth = sum(abs(areas[j]) > abs(areas[i]) and encloses(shapes[j], shapes[i])
                        for j in range(len(spans)))
            if abs(areas[i]) > 50 and (areas[i] < 0) != (depth % 2 == 0):
                for k, point in zip(range(span.start, span.stop), list(glyph.coordinates[span])[::-1]):
                    glyph.coordinates[k] = point
                glyph.flags[span] = glyph.flags[span][::-1]
                # 微调指令按点的序号工作，点序变了就不能再用
                glyph.program = Program()
                glyph.program.fromBytecode(b"")
    out = io.BytesIO()
    font.save(out)
    return out.getvalue()


def load_face(path, size, weight=700):
    face = ImageFont.truetype(io.BytesIO(repaired(path)), size)
    try:
        face.set_variation_by_axes([weight])
    except OSError:
        pass
    return face


def gradient(stops, height, width):
    ys = np.linspace(0, 1, height)
    rgb = np.stack([np.interp(ys, [s[0] for s in stops], [s[1][i] for s in stops])
                    for i in range(3)], axis=1)
    return np.repeat(rgb[:, None, :], width, axis=1)


class Atlas:
    """EuroLand 导出时不读字形坐标，而是按顺序紧挨着重新排列，这里的排法必须与它一致。"""

    def __init__(self, width, height, line, color):
        self.size, self.line = (width, height), line
        self.pixels = np.zeros((height, width, 4), np.uint8)
        self.pixels[..., :3] = color[::-1]
        self.x = self.y = 0
        self.cells = []

    def place(self, char, cell):
        h, w = cell.shape[:2]
        if self.x + w > self.size[0]:
            self.x, self.y = 0, self.y + self.line
        if self.y + self.line > self.size[1]:
            raise SystemExit("字形超出贴图容量，请增大贴图或减少字符")
        self.pixels[self.y:self.y + h, self.x:self.x + w] = cell
        self.cells.append((char, self.x, self.y, w, h))
        self.x += w


def ink_box(face, char, size, bold=0):
    """墨迹的实际范围，以基线起点为原点。getbbox 会算上字宽，不能用来定位标点。"""
    canvas = Image.new("L", (size * 3, size * 3), 0)
    ImageDraw.Draw(canvas).text((size, size * 2), char, font=face, fill=255, anchor="ls", stroke_width=bold)
    box = canvas.getbbox()
    return tuple(v - o for v, o in zip(box, (size, size * 2) * 2)) if box else (0, 0, 0, 0)


def render(chars, paths, em, line, size, stops, bold=0, outline=0, spacing=0, icons=(), margin=None):
    """paths 依次是首选字体和备用字体，bold 是笔画加粗的像素数。"""
    faces, left = {}, set(chars)
    for path in paths:
        lost = missing_glyphs(path, left)
        face = load_face(path, em)
        faces.update(dict.fromkeys(left - lost, face))
        left = lost
    base = tuple(int(v) for v in stops[-1][1])
    atlas = Atlas(*size, line, base)
    if left:
        raise SystemExit("字体缺少字形：" + "".join(sorted(left)))
    # 以汉字的墨迹范围在格内居中
    boxes = {char: (0, 0, 0, 0) if char in BLANK else ink_box(faces[char], char, em, bold)
             for char in sorted(chars)}
    _, top, _, bottom = boxes.get("国") or ink_box(load_face(paths[0], em), "国", em, bold)
    baseline = round((line - (bottom - top)) / 2 - top)
    # 给拉丁字母的下伸部分留出位置
    lowest = max([b[3] for c, b in boxes.items() if c not in "|{}[]"], default=bottom)
    baseline = min(baseline, line - lowest - outline - 1)
    if margin is None:
        margin = max(outline * 2 - 1, 1)
    ink_top, ink_bottom = baseline + top, baseline + bottom
    shade = np.zeros((line, 3))
    ramp = gradient(stops, max(1, ink_bottom - ink_top), 1)[:, 0]
    for y in range(line):
        shade[y] = ramp[min(max(y - ink_top, 0), len(ramp) - 1)]
    blank = np.zeros((line, 1, 4), np.uint8)
    blank[..., :3] = base[::-1]
    cells = {10: np.repeat(blank, 8, axis=1), SOFT: blank}
    for char in sorted(chars):
        box = boxes[char]
        face = faces[char]
        width = round(em * BLANK[char] if char in BLANK else face.getlength(char)) + spacing
        offset = spacing // 2
        if char in NARROW:
            width = round(em * 0.62)
            ink = box[2] - box[0]
            left = {"“": 0.8, "‘": 0.8, "（": 0.7, "《": 0.7}.get(char, 0.25)
            offset = round((width - ink) * left) - box[0]
        # 墨迹和描边都留在格内，避免被裁掉或混进相邻字形
        offset = max(offset, margin - box[0])
        width = max(width, offset + box[2] + margin, 4)
        width += width % 2
        mask = Image.new("L", (width, line), 0)
        # 字体里没有的空格会画成缺字方框，所以空格一律留空
        if char not in BLANK:
            ImageDraw.Draw(mask).text((offset, baseline), char, font=face, fill=255, anchor="ls",
                                      stroke_width=bold)
        alpha = np.asarray(mask, float) / 255
        rgb = np.repeat(shade[:, None, :], width, axis=1)
        if outline:
            shadow = mask.filter(ImageFilter.MaxFilter(outline * 2 + 1)).filter(
                ImageFilter.GaussianBlur(outline / 2))
            under = np.asarray(shadow, float) / 255 * 0.85
            total = alpha + under * (1 - alpha)
            dark = np.array([34.0, 14, 4])
            with np.errstate(invalid="ignore", divide="ignore"):
                mixed = (rgb * alpha[..., None] + dark * (under * (1 - alpha))[..., None]) / total[..., None]
            rgb = np.where(total[..., None] > 0.004, mixed, dark)
            alpha = total
        cell = np.zeros((line, width, 4), np.uint8)
        cell[..., :3] = np.clip(rgb[..., ::-1] + 0.5, 0, 255)
        cell[..., 3] = np.clip(alpha * 255 + 0.5, 0, 255)
        cells[ord(char)] = cell
    for char, image in icons:
        cell = np.zeros((line, image.shape[1], 4), np.uint8)
        y = (line - image.shape[0]) // 2
        cell[y:y + image.shape[0]] = image
        cells[char] = cell
    for char in sorted(cells):
        atlas.place(char, cells[char])
    return atlas


def missing_glyphs(path, chars):
    cmap = TTFont(str(path), lazy=True).getBestCmap()
    return {c for c in chars if ord(c) not in cmap and c not in BLANK}


def button_icons(data, scale):
    """从英文字库取出按键图标，按中文字库的行高放大。"""
    font = elf_file.Font(data, "INGAMEFONT", "INGAMEFONT1")
    pixels = elf_file.Texture(data, "INGAMEFONT1").bgra
    icons = {}
    for char, x, y, w, h, source in font.cells:
        if source and char > 0xA0 and char != ord("®"):
            image = Image.fromarray(pixels[y:y + h, x:x + w].copy(), "RGBA")
            icons[char] = np.asarray(image.resize((round(w * scale), round(h * scale)), Image.LANCZOS))
    return sorted(icons.items())


LOGO = "LogoNew_TitleScreen01"
LOADING = "loading_korean_V4"


def text_strip(text, paths, em, height):
    """按标题图的金色描边样式画一行字。"""
    scale, line = 4, height * 4
    atlas = render(set(text), paths, em * scale, line, (4096, line * 2), GOLD, bold=3,
                   outline=scale + 2, spacing=scale, margin=1)
    cells = {c[0]: c for c in atlas.cells}
    strip = np.concatenate([atlas.pixels[y:y + h, x:x + w] for _, x, y, w, h in
                            (cells[ord(c)] for c in text)], axis=1)
    return Image.fromarray(strip.copy(), "RGBA").resize((strip.shape[1] // scale, height), Image.LANCZOS)


def draw_logo(data, paths, title):
    """在英文标题图下方写入中文副标题。"""
    strip = text_strip(title, paths, 24, 34)
    image = Image.fromarray(elf_file.Texture(data, LOGO).bgra.copy(), "RGBA")
    image.alpha_composite(strip, ((image.width - strip.width) // 2 + 2, 201))
    return elf_file.set_texture(data, LOGO, np.asarray(image))


def draw_loading(data, paths, title, text):
    """加载画面：保留英文标题，擦掉“LOADING”，写入中文副标题和提示。"""
    base = elf_file.Texture(data, "loading_english").bgra.copy()
    # 提示文字所在的横条，用上下相邻的底纹镜像过渡来覆盖
    top, bottom = 410, 460
    size = bottom - top
    mix = np.linspace(0, 1, size)[:, None, None]
    base[top:bottom] = np.rint(base[top - size:top][::-1] * (1 - mix)
                               + base[bottom:bottom + size][::-1] * mix).astype(np.uint8)
    image = Image.fromarray(base, "RGBA")
    for line, em, height, top in ((title, 22, 32, 262), (text, 24, 34, 416)):
        strip = text_strip(line, paths, em, height)
        image.alpha_composite(strip, ((image.width - strip.width) // 2 + 2, top))
    # 补丁只以简体中文启动，用不到的几种语言涂黑，减小压缩包
    for name in ("spanish", "italian", "german", "french"):
        data = elf_file.set_pixels(data, f"loading_{name}", np.full((512, 512, 4), (0, 0, 0, 255), np.uint8))
    return elf_file.set_pixels(data, LOADING, np.asarray(image))


def apply(data, name, texture, atlas):
    data = elf_file.set_font(data, name, texture, atlas.cells, atlas.size)
    return elf_file.set_texture(data, texture, atlas.pixels)


def preview(atlas, path):
    image = atlas.pixels[..., [2, 1, 0, 3]]
    back = Image.new("RGBA", atlas.size, (52, 70, 96, 255))
    back.alpha_composite(Image.fromarray(image, "RGBA"))
    back.convert("RGB").save(pathlib.Path(path))


def render_to(path, *args, **options):
    """生成字库贴图并存一张预览图。"""
    atlas = render(*args, **options)
    preview(atlas, path)
    return atlas
