"""绘制主菜单的中文标题图。

图腾和下划线以轮廓坐标保存，标题用字体绘制，再统一加上金属斜面和光晕。坐标以图腾圆环的
中心为原点，与原版标题图对齐，菜单里的闪光动画才会落在圆环上。
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

SIZE = 2048, 1024
# 原版 512×256 的标题图里，圆环中心在 (270, 122)
CENTRE = 1080, 488
SCALE = 0.3795
# 圆环偏右，原版如此；文字向左收，使整体对准画面中央的菜单
SHIFT = -48
# 只存右半边，左半边镜像
EMBLEM = [(0, 641), (49, 557), (64, 515), (72, 474), (92, 281), (179, 218), (203, 195), (234, 156),
          (249, 133), (266, 93), (273, 65), (274, 31), (267, -27), (237, -95), (203, -142), (169, -175),
          (167, -213), (161, -245), (139, -319), (107, -404), (88, -445), (54, -497), (81, -293),
          (84, -248), (84, -147), (132, -99), (149, -75), (162, -45), (169, -10), (170, 30), (166, 61),
          (157, 95), (140, 121), (121, 142), (93, 164), (62, 180), (31, 189), (0, 191)]
DOT = 0, -199, 37
LINE = [(1630, 614), (1574, 579), (1498, 608), (1419, 627), (1392, 630), (134, 613), (106, 668),
        (1434, 672), (1482, 668), (1559, 651), (1621, 624), (1630, 617)]
LINE_DROP = 88
GOLD = [(0, (255, 204, 77)), (.42, (255, 158, 41)), (.55, (237, 102, 20)), (1, (255, 178, 51))]
GOLD_SOFT = [(0, (255, 219, 115)), (.5, (255, 168, 51)), (1, (237, 107, 26))]
GOLD_EMBLEM = [(0, (255, 189, 64)), (.5, (255, 219, 107)), (1, (255, 204, 41))]


def blur(a, sigma):
    """高斯模糊，按行列分别卷积。"""
    radius = max(1, int(sigma * 3))
    kernel = np.exp(-(np.arange(-radius, radius + 1) / sigma) ** 2 / 2)
    kernel /= kernel.sum()
    for axis in (0, 1):
        size = a.shape[axis] + 2 * radius
        shape = [1, 1]
        shape[axis] = size // 2 + 1
        spectrum = np.fft.rfft(kernel, size).reshape(shape)
        full = np.fft.irfft(np.fft.rfft(a, size, axis) * spectrum, size, axis)
        a = np.take(full, np.arange(radius, radius + a.shape[axis]), axis)
    return a


def smooth(points):
    """磨圆平缓的转角，保留尖角。"""
    for _ in range(3):
        out = []
        for i, here in enumerate(points):
            before, here, after = np.array([points[i - 1], here, points[(i + 1) % len(points)]], float)
            a, b = here - before, after - here
            turn = np.dot(a, b) / (np.hypot(*a) * np.hypot(*b))
            out += [here] if turn < .72 else [here - a / 4, here + b / 4]
        points = out
    return points


def polygon(draw, points, k, drop=0):
    if points[0][0]:
        # 下划线分左右两段，内端贴着图腾，外端随文字左移
        halves = [[(side * x + (SHIFT / SCALE if x > 1000 else 0), y) for x, y in points] for side in (1, -1)]
    else:
        halves = [points + [(-x, y) for x, y in reversed(points) if x]]
    for half in halves:
        draw.polygon([((CENTRE[0] + x * SCALE) * k, (CENTRE[1] + (y + drop) * SCALE) * k)
                      for x, y in smooth(half)], fill=255)


def shape(paint, k=4):
    """以四倍尺寸绘制蒙版再缩小，边缘更平滑。"""
    image = Image.new("L", (SIZE[0] * k, SIZE[1] * k), 0)
    paint(ImageDraw.Draw(image), k)
    return np.asarray(image.resize(SIZE, Image.LANCZOS), float) / 255


def text(chars, path, size, weight, centres, middle, stroke=0):
    def paint(draw, k):
        font = ImageFont.truetype(str(path), round(size * k))
        if weight:
            font.set_variation_by_axes([weight])
        boxes = [font.getbbox(c) for c in chars]
        y = middle * k - (min(b[1] for b in boxes) + max(b[3] for b in boxes)) / 2
        for char, box, x in zip(chars, boxes, centres):
            draw.text((x * k - (box[0] + box[2]) / 2, y), char, font=font, fill=255, stroke_width=stroke * k)
    return shape(paint)


def metal(mask, top, bottom, stops, bevel):
    """按高度渐变着色，左上方受光。"""
    image = Image.fromarray(np.uint8(mask * 255 + .5))
    height = np.zeros(mask.shape)
    for _ in range(bevel):
        height += np.asarray(image, float) / 255
        image = image.filter(ImageFilter.MinFilter(3))
    dy, dx = np.gradient(blur(height, 1.3))
    light = dx * .45 + dy * .9
    at = np.clip((np.arange(SIZE[1]) - top) / (bottom - top), 0, 1)
    colour = np.stack([np.interp(at, [s[0] for s in stops], [s[1][c] / 255 for s in stops])
                       for c in range(3)], -1)[:, None]
    colour = colour * (1 + np.clip(light, -1, 0) * .62)[..., None]
    return np.clip(colour + (1 - colour) * (np.clip(light, 0, 1) * .72)[..., None], 0, 1)


class Canvas:
    """带透明度的画布，颜色按预乘存放。"""

    def __init__(self):
        self.rgb = np.zeros((SIZE[1], SIZE[0], 3))
        self.alpha = np.zeros((SIZE[1], SIZE[0]))

    def over(self, colour, alpha):
        alpha = np.clip(alpha, 0, 1)
        self.rgb = np.asarray(colour) * alpha[..., None] + self.rgb * (1 - alpha)[..., None]
        self.alpha = alpha + self.alpha * (1 - alpha)

    def pixels(self):
        with np.errstate(invalid="ignore", divide="ignore"):
            rgb = np.where(self.alpha[..., None] > 1 / 512, self.rgb / self.alpha[..., None], 0)
        bgra = np.dstack([rgb[..., ::-1], self.alpha])
        return np.uint8(np.clip(bgra, 0, 1) * 255 + .5)


def draw(title_font, sub_font):
    """返回 BGRA 像素。"""
    cx, cy = CENTRE
    yy, xx = np.mgrid[0:SIZE[1], 0:SIZE[0]].astype(float)
    canvas = Canvas()

    # 图腾背后的锥形光晕和光线
    down = np.clip((yy - 90) / (cy + 40 - 90), 0, 1)
    cone = blur(((np.abs(xx - cx) < 560 * down ** 1.6 + 14) & (yy > 90) & (yy < cy + 20)).astype(float), 26)
    distance = np.hypot(xx - cx, yy - cy)
    angle = np.arctan2(yy - cy, xx - cx)
    rays = sum(np.maximum(0, np.cos(k * angle + p)) ** e for k, p, e in ((9, 1, 14), (14, .4, 18), (23, 2, 22)))
    near = np.exp(-np.hypot((xx - cx) / 473, (yy - cy) / 231))
    glow = np.clip(cone * (.25 + .9 * near + .45 * rays * np.exp(-distance / 286)), 0, 1)
    warm = np.clip(near ** 1.5, 0, 1)[..., None]
    canvas.over(np.array([.86, .16, .03]) * (1 - warm) + np.array([1, .52, .12]) * warm, glow)

    middle = cy + round(405 * SCALE) - 8
    title = text("斯芬克斯", title_font, 242, 0, [cx + SHIFT * .6 + x for x in (-492, -243, 243, 492)],
                 middle, 3)
    line = shape(lambda d, k: polygon(d, LINE, k, LINE_DROP))
    lower = cy + 366
    sub = text("与被诅咒的木乃伊", sub_font, 114, 800,
               [cx + SHIFT + (i - 3.5) * 140 for i in range(8)], lower)

    def emblem(d, k):
        polygon(d, EMBLEM, k)
        x, y, r = (v * SCALE * k for v in DOT)
        d.ellipse([cx * k + x - r, cy * k + y - r, cx * k + x + r, cy * k + y + r], fill=255)
    totem = shape(emblem)

    letters = np.maximum(np.maximum(title, line), sub)
    # 菜单背景明暗不定，字的四周垫一层深色
    for sigma, strength in ((16, 1.15), (5, 1.9)):
        canvas.over((.04, .008, 0), np.clip(blur(letters, sigma) * strength, 0, 1) * .85)
    canvas.over((.10, .02, 0), np.clip(blur(totem, 4) * 1.2, 0, 1) * .6)
    canvas.over(metal(line, cy + 253, cy + 295, GOLD_SOFT, 5), line)
    canvas.over(metal(title, middle - 118, middle + 118, GOLD, 9), title)
    canvas.over(metal(totem, cy - 190, cy + 243, GOLD_EMBLEM, 11), totem)
    canvas.over(metal(sub, lower - 56, lower + 56, GOLD_SOFT, 4), sub)

    # 圆环中心的闪光和横向光线
    beam = np.clip(np.exp(-np.abs(xx - cx) / 236) - .02, 0, 1) * np.exp(-((yy - cy) / (2.5 + 10 * np.exp(-np.abs(xx - cx) / 165))) ** 2)
    canvas.over((1, .66, .2), np.exp(-(distance / 97) ** 2) * .8)
    canvas.over((1, .84, .45), beam)
    canvas.over((1, .97, .84), np.exp(-(distance / 46) ** 2))
    return canvas.pixels()
