"""把译文写入文本表与关卡表的副本。"""
import csv
import pathlib
import sys

import xlrd
import xlwt

import glossary
import linebreak
import markup

ROOT = pathlib.Path(__file__).resolve().parent.parent
LOCALE = ROOT / "locales" / "zh-CN"
MARKER = "MARKER_SIMPCHINESE"
KEY, ENGLISH, DEAD = 3, 5, 2


def load_catalog(locale=LOCALE):
    """返回 {(文本名, 原文指纹): (分组, 译文)}。"""
    catalog = {}
    for path in sorted((locale / "text").glob("*.tsv")):
        with open(path, encoding="utf-8", newline="") as f:
            rows = csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE)
            next(rows)
            for number, row in enumerate(rows, 2):
                if len(row) != 3:
                    raise SystemExit(f"{path.name}:{number}: 需要 3 列")
                key, source, text = row
                if catalog.setdefault((key, source), (path.stem, text)) != (path.stem, text):
                    raise SystemExit(f"{path.name}:{number}: {key} 重复且译文不同")
    return catalog


def copy_book(book, edit):
    out = xlwt.Workbook(encoding="utf-8")
    for sheet in book.sheets():
        rows = [[c.value if c.ctype != xlrd.XL_CELL_BOOLEAN else bool(c.value)
                 for c in sheet.row(r)] for r in range(sheet.nrows)]
        rows = edit(sheet, rows)
        target = out.add_sheet(sheet.name)
        for r, row in enumerate(rows):
            for c, value in enumerate(row):
                if value != "":
                    target.write(r, c, value)
    return out


def final_text(section, english, translation):
    head, body, tail = markup.split(english)
    target = markup.expand(translation)
    errors = markup.tag_errors(body, target)
    return linebreak.apply(section, head + target + tail), errors


def build_messages(source, output, catalog):
    book = xlrd.open_workbook(str(source))
    used, errors, texts, entries = set(), [], {}, []

    def edit(sheet, rows):
        if sheet.name != "Messages":
            return rows
        marks = rows[2]
        if MARKER in marks:
            raise SystemExit("文本表已经有中文列，请使用未修改的原始文件")
        at = marks.index("MARKER_LANGUAGE_END")
        for r, row in enumerate(rows):
            value = ""
            if r == 0:
                value = ""
            elif r == 1:
                value = "Simplified Chinese"
            elif r == 2:
                value = MARKER
            elif row[KEY]:
                english = str(row[ENGLISH])
                key = str(row[KEY]).removeprefix("HT_Text_")
                ident = (key, markup.digest(english))
                value = row[ENGLISH]
                if ident in catalog:
                    used.add(ident)
                    value, bad = final_text(catalog[ident][0], english, catalog[ident][1])
                    errors.extend(f"{key}: {e}" for e in bad)
                    texts[key] = (catalog[ident][0], value)
                    entries.append((key, catalog[ident][0], english, catalog[ident][1]))
            row.insert(at, value)
        return rows

    copy = copy_book(book, edit)
    errors += [f"{k}: 游戏文本里找不到对应的原文 ({h})" for k, h in catalog if (k, h) not in used]
    terms = glossary.load(LOCALE / "glossary.tsv")
    found, places = glossary.check(terms, entries)
    errors += found
    if errors:
        raise SystemExit("\n".join(errors))
    page = glossary.document(terms, places)
    (ROOT / "docs" / "GLOSSARY.md").write_text(page, encoding="utf-8", newline="\n")
    copy.save(str(output))
    return texts


def build_levels(source, output):
    book = xlrd.open_workbook(str(source))

    def edit(sheet, rows):
        if sheet.name != "Data Sheet 1":
            return rows
        names = [row[3] for row in rows]
        at = names.index("HT_File_F00_FrontEnd_Korean")
        if "HT_File_F00_FrontEnd_SimpChinese" not in names:
            clone = list(rows[at])
            clone[3] = "HT_File_F00_FrontEnd_SimpChinese"
            rows.insert(at + 1, clone)
        return rows

    copy_book(book, edit).save(str(output))


def run(original, workspace):
    linebreak.load_words(LOCALE / "words.txt")
    sheets = pathlib.Path("Sphinx/Grafix/Spreadsheets")
    texts = build_messages(original / sheets / "SphinxText.xls",
                           workspace / sheets / "SphinxText.xls", load_catalog())
    build_levels(original / sheets / "LevelData.xls", workspace / sheets / "LevelData.xls")
    return texts


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(len(run(pathlib.Path(sys.argv[1]), pathlib.Path(sys.argv[2]))), "条中文文本")
