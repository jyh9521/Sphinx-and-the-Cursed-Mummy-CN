"""从本机安装的游戏与官方编辑工具生成中文版补丁。

用法：python tools/build.py --game <游戏目录> --fonts <字体目录>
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
import logo
import menu_layout

ROOT = pathlib.Path(__file__).resolve().parent.parent
MISC = pathlib.Path("Sphinx/Grafix/Maps/Misc")
SCRIPTS = pathlib.Path("Sphinx/Grafix/Animations/Scripts")
BINARY = pathlib.Path("Sphinx/Binary/_bin_PC")
# 引擎存放资源的内存共 100 MB，主菜单时 F00、O01、Fonts 同时在内存里，两项都留出余量
SIZE_LIMIT = 28 << 20
TOTAL_LIMIT = 64 << 20
TITLE = "斯芬克斯与被诅咒的木乃伊"

# 工程文件 -> 导出文件，资源编号
EXPORTS = {
    MISC / "FE_Main_SimpChinese.elf": ("F00_SimC.edb", 0x01FFFFE9),
    MISC / "FE_Misc_SimpChinese.elf": ("O01_SimC.edb", 0x01FFFFE8),
    SCRIPTS / "OO_Fonts.elf": ("Fonts.edb", 0x010000F2),
    MISC / "OO_LevelData.elf": ("OO_LData.edb", 0x01000273),
    MISC / "OO_LSDataPS2.elf": ("OO_LSDPS.edb", 0x01000271),
    MISC / "Text.ELF": ("Text.edb", 0x010000E7),
}
# 选中光效的移动量。大号脚本在 FE_Main 和 FE_Misc 里各有一份，标识相同，两处必须一致
GLOW = -0.06, -0.20
GLOW_SMALL = -0.20, -0.38


def rename(data, old_hash, new_hash, old_file, new_file):
    data = elf_file.replace_once(data, elf_file.pascal(old_hash), elf_file.pascal(new_hash))
    old, new = elf_file.pascal(old_file), elf_file.pascal(new_file)
    if data.count(old) != 5:
        raise SystemExit(f"工程文件里的 {old_file} 数量与预期不符")
    return data.replace(old, new)


def prepare(tools, work, fonts):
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
    main = (tools / MISC / "FE_Main.elf").read_bytes()
    misc = (tools / MISC / "FE_Misc.ELF").read_bytes()
    dialogue_project = (tools / SCRIPTS / "OO_Fonts.elf").read_bytes()
    icons = build_fonts.button_icons(misc, 1.6)
    game_chars = chars - {chr(c) for c, _ in icons}
    # 碑刻风格的大写字体对应站酷小薇体，Albertus 对应朱雀仿宋，主菜单为了易读用思源宋体
    spare = fonts / "NotoSerifSC[wght].ttf"
    title = [fonts / "ZCOOLXiaoWei-Regular.ttf", spare]
    body = [fonts / "ZhuqueFangsong-Regular.ttf", spare]

    previews = ROOT / "build/preview"
    previews.mkdir(parents=True, exist_ok=True)
    # 原版的提示小字与游戏内大字同一字体，行高不到三分之二，所以单独做一套
    jobs = dict(
        menu=((menu_chars, [spare], 64, 78, (4096, 2048), build_fonts.GOLD),
              dict(weight=600, outline=3, spacing=2)),
        small=((menu_chars, body, 46, 56, (4096, 1024), build_fonts.CREAM),
               dict(bold=1.2, outline=1, spacing=2)),
        ingame=((game_chars, title, 52, 67, (4096, 2048), build_fonts.PALE),
                dict(bold=1.3, outline=2, spacing=2, icons=icons)),
        prompt=((game_chars, title, 42, 52, (4096, 2048), build_fonts.PALE),
                dict(bold=0.8, outline=1, spacing=2, icons=build_fonts.button_icons(misc, 1.3))),
        dialogue=((chars, body, 52, 62, (4096, 2048), build_fonts.WHITE), dict(bold=0.9, spacing=2)))
    with concurrent.futures.ProcessPoolExecutor(len(jobs) + 1) as pool:
        running = {name: pool.submit(build_fonts.render_to, previews / f"{name}.png", *args, **options)
                   for name, (args, options) in jobs.items()}
        title_image = pool.submit(logo.draw, title[0], spare)
        atlases = {name: job.result() for name, job in running.items()}

    main = build_fonts.apply(main, "MENU_FONT", "MENU_FONT", atlases["menu"])
    main = build_fonts.apply(main, "MENU_FONT_SMALL", "MENU_FONT_SMALL", atlases["small"])
    main = elf_file.set_texture(main, build_fonts.LOGO, title_image.result())
    main = menu_layout.centre(main, "HT_Text_OptionsMenu_Select", "HT_Text_Menu_Cross")
    main = menu_layout.rescale(main, "0.65", "0.85")
    main = menu_layout.shift_highlight(main, "HT_Script_Button_Highlight_Stretch", *GLOW)
    main = rename(main, "HT_File_F00_FrontEnd", "HT_File_F00_FrontEnd_SimpChinese",
                  "F00_Fron.edb", "F00_SimC.edb")
    (work / MISC / "FE_Main_SimpChinese.elf").write_bytes(main)

    misc = build_fonts.apply(misc, "INGAMEFONT", "INGAMEFONT1", atlases["ingame"])
    misc = build_fonts.apply(misc, "INGAMEFONT_Small", "INGAMEFONT_Small", atlases["prompt"])
    misc = menu_layout.shift_highlight(misc, "HT_Script_Button_Highlight_Stretch", *GLOW)
    misc = menu_layout.shift_highlight(misc, "HT_Script_Button_Highlight_Stretch_Small", *GLOW_SMALL)
    misc = rename(misc, "HT_File_O01_PickUps", "HT_File_O01_PickUps_SimpChinese",
                  "O01_Pick.edb", "O01_SimC.edb")
    (work / MISC / "FE_Misc_SimpChinese.elf").write_bytes(misc)

    # 开始新游戏和切换关卡时，引擎按语言编号读取加载画面的子文件，简体中文是 28 号。
    # 原版没有这一份，会弹出 LoadGeoSubFile 报错，这里用韩文那份改成
    loading = (tools / MISC / "OO_LSDataPS2.elf").read_bytes()
    loading = build_fonts.draw_loading(loading, title, TITLE, "加载中……")
    loading = elf_file.replace_once(loading, elf_file.pascal("HT_Entity_LS_DefaultLS_Korean"),
                                    elf_file.pascal("HT_Entity_LS_DefaultLS_SimpChinese"))
    loading = elf_file.replace_once(loading, elf_file.pascal("HT_SubFile_File12"),
                                    elf_file.pascal("HT_SubFile_File28"))
    (work / MISC / "OO_LSDataPS2.elf").write_bytes(loading)

    # 官方工程里的日文字体只有占位字形，改作简体中文对话字体，其他语言不受影响
    old, new = "AlbertusMedium JAPAN", "AlbertusMedium SIMPCHINESE"
    data = build_fonts.apply(dialogue_project, old, old, atlases["dialogue"])
    data = elf_file.replace_once(data, elf_file.pascal("HT_SubFile_File07"),
                                 elf_file.pascal("HT_SubFile_File20"), data.find(elf_file.pascal(old)))
    data = elf_file.replace_once(data, elf_file.pascal("HT_Font_Default_JAPAN"),
                                 elf_file.pascal("HT_Font_Default_SIMPCHINESE"))
    data = data.replace(elf_file.pascal(old), elf_file.pascal(new))
    (work / SCRIPTS / "OO_Fonts.elf").write_bytes(data)
    return texts, atlases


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
    total = sum((work / BINARY / name).stat().st_size for name in ("F00_SimC.edb", "O01_SimC.edb", "Fonts.edb"))
    if total > TOTAL_LIMIT:
        raise SystemExit(f"常驻文件合计 {total / 1e6:.0f} MB，内存余量不足，请缩小贴图")
    for name, number in EXPORTS.values():
        data = (work / BINARY / name).read_bytes()
        if data[:4] != b"MOEG" or struct.unpack_from("<I", data, 4)[0] != number:
            raise SystemExit(f"{name} 的资源编号不正确")
        if len(data) > SIZE_LIMIT:
            raise SystemExit(f"{name} 有 {len(data) / 1e6:.0f} MB，引擎分配不出这么大的内存，请检查贴图是否压缩")
    for name, font, count in (("F00_SimC.edb", "menu", 1), ("F00_SimC.edb", "small", 1),
                              ("O01_SimC.edb", "ingame", 1), ("O01_SimC.edb", "prompt", 1),
                              ("Fonts.edb", "dialogue", 1)):
        if check_glyphs((work / BINARY / name).read_bytes(), atlases[font]) != count:
            raise SystemExit(f"{name} 的字形坐标与字库 {font} 不一致")
    if struct.pack("<I", 0x0800001C) not in (work / BINARY / "OO_LSDPS.edb").read_bytes()[:0x1000]:
        raise SystemExit("OO_LSDPS.edb 缺少简体中文的加载画面")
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
    with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for path in sorted(folder.rglob("*")):
            if path.is_file():
                z.write(path, path.relative_to(folder.parent))
    return archive


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser()
    parser.add_argument("--game", required=True, type=pathlib.Path, help="游戏安装目录")
    parser.add_argument("--fonts", required=True, type=pathlib.Path, help="存放三个字体文件的目录")
    parser.add_argument("--version", default="dev")
    args = parser.parse_args()
    tools = args.game / "Tools"
    if not (tools / "EngineX/utils/EuroLandRedux.exe").exists():
        raise SystemExit("游戏目录里没有 Tools，请先安装官方编辑工具 DLC")
    work = ROOT / "build/x"
    work.mkdir(parents=True, exist_ok=True)
    texts, atlases = prepare(tools, work, args.fonts)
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
