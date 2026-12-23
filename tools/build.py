"""从本机安装的游戏与官方编辑工具生成中文版补丁。

用法：python tools/build.py --game <游戏目录> --font <Noto Serif SC 字体文件>
"""
import argparse
import concurrent.futures
import os
import pathlib
import re
import shutil
import string
import struct
import subprocess
import sys
import zipfile

import numpy as np

import build_fonts
import build_text
import elf_file
import menu_layout

ROOT = pathlib.Path(__file__).resolve().parent.parent
MISC = pathlib.Path("Sphinx/Grafix/Maps/Misc")
SCRIPTS = pathlib.Path("Sphinx/Grafix/Animations/Scripts")
BINARY = pathlib.Path("Sphinx/Binary/_bin_PC")
TITLE = "斯芬克斯与诅咒木乃伊"

# 工程文件 -> 导出文件，资源编号
EXPORTS = {
    MISC / "FE_Main_SimpChinese.elf": ("F00_SimC.edb", 0x01FFFFE9),
    MISC / "FE_Misc_SimpChinese.elf": ("O01_SimC.edb", 0x01FFFFE8),
    SCRIPTS / "OO_Fonts.elf": ("Fonts.edb", 0x010000F2),
    MISC / "OO_LevelData.elf": ("OO_LData.edb", 0x01000273),
    MISC / "Text.ELF": ("Text.edb", 0x010000E7),
}


def rename(data, old_hash, new_hash, old_file, new_file):
    data = elf_file.replace_once(data, elf_file.pascal(old_hash), elf_file.pascal(new_hash))
    if data.count(old_file) != 5:
        raise SystemExit(f"工程文件里的 {old_file!r} 数量与预期不符")
    return data.replace(old_file, new_file)


def prepare(tools, work, font):
    """复制所需的原始工程，写入中文文本与字库。"""
    sheets = pathlib.Path("Sphinx/Grafix/Spreadsheets")
    for folder in (MISC, SCRIPTS, sheets, BINARY / "BuildData"):
        (work / folder).mkdir(parents=True, exist_ok=True)
    for path in (tools / sheets).glob("*.xls"):
        shutil.copy2(path, work / sheets)
    shutil.copytree(tools / "Sphinx/GameSpec", work / "Sphinx/GameSpec", dirs_exist_ok=True)
    memcard = pathlib.Path("EngineX/Docs/MemCardText.xls")
    if (tools / memcard).exists():
        (work / memcard).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(tools / memcard, work / memcard)
    (work / "NoPerformanceStats.key").touch()
    for name in ("OO_LevelData.elf", "Text.ELF"):
        shutil.copy2(tools / MISC / name, work / MISC)

    texts = build_text.run(tools, work)
    chars, menu_chars = build_fonts.charsets(work / sheets / "SphinxText.xls")
    main = (tools / MISC / "FE_Main_Korean.elf").read_bytes()
    misc = (tools / MISC / "FE_Misc_Korean.ELF").read_bytes()
    fonts = (tools / SCRIPTS / "OO_Fonts.elf").read_bytes()
    icons = build_fonts.button_icons(misc)
    game_chars = chars - {chr(c) for c, _ in icons}
    draw, gold, white = build_fonts.render, build_fonts.GOLD, build_fonts.WHITE

    menu = draw(menu_chars, font, 64, 84, (4096, 2048), gold, 700, outline=3, spacing=2)
    small = draw(menu_chars, font, 44, 56, (4096, 1024), white, 600, spacing=2)
    ingame = draw(game_chars, font, 52, 68, (4096, 2048), gold, 700, outline=2, spacing=2, icons=icons)
    dialogue = draw(chars, font, 52, 62, (4096, 2048), white, 600, spacing=2)
    previews = ROOT / "build/preview"
    previews.mkdir(parents=True, exist_ok=True)
    for name, atlas in dict(menu=menu, small=small, ingame=ingame, dialogue=dialogue).items():
        build_fonts.preview(atlas, previews / f"{name}.png")

    main = build_fonts.apply(main, "Menu_Font_Korean", "font_korean_test", menu)
    main = build_fonts.apply(main, "Menu_Font_Small", "Menu_Font_Small", small)
    main = build_fonts.draw_logo(main, (tools / MISC / "FE_Main.elf").read_bytes(), font, TITLE)
    main = menu_layout.apply(main, {"HT_Text_OptionsMenu_Select"})
    main = rename(main, "HT_File_F00_FrontEnd_Korean", "HT_File_F00_FrontEnd_SimpChinese",
                  b"F00_Kore", b"F00_SimC")
    (work / MISC / "FE_Main_SimpChinese.elf").write_bytes(main)

    misc = build_fonts.apply(misc, "IngameFont", "IngameFont", ingame)
    misc = build_fonts.apply(misc, "ingameFont_Small", "ingameFont_Small", ingame)
    misc = menu_layout.apply(misc)
    misc = rename(misc, "HT_File_O01_PickUps_Korean", "HT_File_O01_PickUps_SimpChinese",
                  b"O01_Kore", b"O01_SimC")
    (work / MISC / "FE_Misc_SimpChinese.elf").write_bytes(misc)

    # 官方工程里的日文字体只有占位字形，改作简体中文对话字体，其他语言不受影响
    old, new = "AlbertusMedium JAPAN", "AlbertusMedium SIMPCHINESE"
    fonts = build_fonts.apply(fonts, old, old, dialogue)
    fonts = elf_file.replace_once(fonts, elf_file.pascal("HT_SubFile_File07"),
                                  elf_file.pascal("HT_SubFile_File20"), fonts.find(elf_file.pascal(old)))
    fonts = elf_file.replace_once(fonts, elf_file.pascal("HT_Font_Default_JAPAN"),
                                  elf_file.pascal("HT_Font_Default_SIMPCHINESE"))
    fonts = fonts.replace(elf_file.pascal(old), elf_file.pascal(new))
    (work / SCRIPTS / "OO_Fonts.elf").write_bytes(fonts)
    return texts, dict(menu=menu, small=small, ingame=ingame, dialogue=dialogue)


def mount(work):
    """官方工具把路径写死为 X:，导出期间用 subst 映射工作目录。"""
    listed = subprocess.run(["subst"], capture_output=True, text=True, errors="replace").stdout
    current = [l.split("=>")[1].strip() for l in listed.splitlines() if l.upper().startswith("X:")]
    if current:
        if pathlib.Path(current[0]) != work:
            raise SystemExit(f"X: 已映射到 {current[0]}，请先解除映射")
        return False
    if os.path.exists("X:\\"):
        raise SystemExit("X: 已被其他磁盘占用")
    subprocess.run(["subst", "X:", str(work)], check=True)
    return True


def export(tools, work):
    utils = tools / "EngineX/utils"

    def one(item):
        project, (name, _) = item
        output = work / BINARY / name
        output.unlink(missing_ok=True)
        subprocess.run([str(utils / "EuroLandRedux.exe"), "/o", "PC", "X:\\" + str(project)],
                       cwd=utils, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=300)
        if not output.exists():
            raise SystemExit(f"导出失败：{project}")

    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        list(pool.map(one, EXPORTS.items()))
    subprocess.run([str(utils / "XUtil.exe"), "/f", "X:\\Sphinx\\GameSpec\\FilelistPC.scr",
                    "X:\\Sphinx\\Binary\\_bin_PC\\BuildData\\Filelist", "PC", "Final"],
                   cwd=utils / "batch", check=True, stdout=subprocess.DEVNULL, timeout=300)


def check_glyphs(data, atlas):
    """逐个核对导出的字形坐标，返回与字库排列一致的字形表数量。"""
    width, height = atlas.size
    cells = np.array([c[1:] for c in sorted(atlas.cells)], float)
    want = np.stack([cells[:, 0] / width, cells[:, 1] / height,
                     (cells[:, 0] + cells[:, 2]) / width, (cells[:, 1] + cells[:, 3]) / height], axis=1)
    # 每条记录 24 字节：4 个坐标、宽高、保留字段
    floats = np.frombuffer(data, "<f4", len(data) // 4)
    limit = np.array([1.5 / width, 1.5 / height] * 2)
    near = np.ones(len(floats) - len(cells) * 6, bool)
    with np.errstate(invalid="ignore"):
        for row in range(4):
            for col in range(4):
                near &= np.abs(floats[row * 6 + col:][:len(near)] - want[row, col]) < limit[col]
        return sum(bool((np.abs(floats[at:at + len(cells) * 6].reshape(-1, 6)[:, :4] - want) < limit).all())
                   for at in np.flatnonzero(near))


def verify(tools, work, texts, atlases):
    """读回导出结果，核对编号、中文文本与字形数量。"""
    for name, number in EXPORTS.values():
        data = (work / BINARY / name).read_bytes()
        if data[:4] != b"MOEG" or struct.unpack_from("<I", data, 4)[0] != number:
            raise SystemExit(f"{name} 的资源编号不正确")
    for name, font, count in (("F00_SimC.edb", "menu", 1), ("F00_SimC.edb", "small", 1),
                              ("O01_SimC.edb", "ingame", 2), ("Fonts.edb", "dialogue", 1)):
        if check_glyphs((work / BINARY / name).read_bytes(), atlases[font]) != count:
            raise SystemExit(f"{name} 的字形坐标与字库 {font} 不一致")
    header = (tools / "Sphinx/Albert/HashCodes.h").read_text("latin-1")
    codes = {key: struct.pack("<I", int(value, 16)) for key, value in
             re.findall(r"#define\s+HT_Text_(\w+)\s+(0x[0-9a-fA-F]+)", header)}
    data = (work / BINARY / "Text.edb").read_bytes()
    stock = (tools.parent / "_bin_PC/Text.edb").read_bytes()
    dropped = [k for k, code in codes.items() if code in stock and code not in data]
    if dropped:
        raise SystemExit(f"Text.edb 比原版少了 {len(dropped)} 个条目：{dropped[:5]}")
    # 少数条目（例如按键设置）原版也不导出，不参与核对
    live = {k: t for k, (_, t) in texts.items() if codes.get(k, b"\0" * 5) in data}
    lost = [k for k, t in live.items()
            if t.strip() and t.replace("\r", "").split("<")[0].encode("utf-16-le") not in data]
    if lost:
        raise SystemExit(f"Text.edb 缺少 {len(lost)} 条中文文本：{lost[:5]}")
    listing = (work / BINARY / "BuildData/Filelist.txt").read_text("latin-1").lower()
    for name, _ in EXPORTS.values():
        if name.lower() not in listing:
            raise SystemExit(f"文件列表缺少 {name}")
    print(f"已核对 {len(live)} 条文本、{sum(len(a.cells) for a in atlases.values())} 个字形")


def package(work, version):
    folder = ROOT / "dist" / f"Sphinx-CN-{version}"
    if folder.exists():
        shutil.rmtree(folder)
    target = folder / BINARY
    (target / "BuildData").mkdir(parents=True)
    for name, _ in EXPORTS.values():
        shutil.copy2(work / BINARY / name, target)
    shutil.copy2(work / BINARY / "BuildData/Filelist.bin", target / "BuildData")
    for path in (ROOT / "package").iterdir():
        shutil.copy2(path, folder / "Sphinx" if path.name == "launch-help.txt" else folder)
    archive = pathlib.Path(f"{folder}.zip")
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(folder.parent))
    return archive


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", required=True, type=pathlib.Path, help="游戏安装目录")
    parser.add_argument("--font", required=True, type=pathlib.Path, help="Noto Serif SC 可变字体")
    parser.add_argument("--version", default="dev")
    args = parser.parse_args()
    tools = args.game / "Tools"
    if not (tools / "EngineX/utils/EuroLandRedux.exe").exists():
        raise SystemExit("游戏目录里没有 Tools，请先安装官方编辑工具 DLC")
    work = ROOT / "build/x"
    work.mkdir(parents=True, exist_ok=True)
    texts, atlases = prepare(tools, work, args.font)
    mounted = mount(work)
    try:
        export(tools, work)
    finally:
        if mounted:
            subprocess.run(["subst", "X:", "/D"])
    verify(tools, work, texts, atlases)
    archive = package(work, args.version)
    print(f"{archive} {archive.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
