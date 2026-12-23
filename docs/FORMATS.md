# 技术记录

## 语言机制

游戏识别 `-lang zh-Hans`。`Filelist.bin` 里同时有简体中文的前端文件和拾取物文件时，这个语言才会启用。

| 导出文件 | 来源工程 | 作用 |
|---|---|---|
| `F00_SimC.edb` | `FE_Main_Korean.elf` | 主菜单、菜单字体、标题图 |
| `O01_SimC.edb` | `FE_Misc_Korean.ELF` | 游戏内界面字体、按键图标 |
| `Fonts.edb` | `OO_Fonts.elf` | 对话字体 |
| `Text.edb` | `Text.ELF` 与 `SphinxText.xls` | 全部文本 |
| `OO_LData.edb` | `OO_LevelData.elf` 与 `LevelData.xls` | 前端关卡登记 |

`SphinxText.xls` 在 `MARKER_LANGUAGE_END` 前插入 `MARKER_SIMPCHINESE` 列，其他语言不变。对话字体占用原工程里只有占位字形的日文字体对象，编号改为 `HT_Font_Default_SIMPCHINESE`。

## 工程文件（.elf）

这里的 `.elf` 是 EuroLand 工程，不是 Linux 可执行文件。对象依次排列，名称是带长度前缀的字符串。贴图像素为自上而下的 BGRA。

贴图导出设置有三处会影响字体：

- PC 平台块的尺寸字段为 `ffffffff` 时保持原尺寸，原工程里有的贴图会被强制缩小。
- 格式字段写 2，导出为压缩贴图。
- 标志位 `0x80` 会把透明度压成 1 位，字形边缘出现锯齿，因此要清除。

## 换行

游戏只在空白处换行，中文需要预先写入断行点。`tools/linebreak.py` 用 jieba 分词，按文本类型处理：

| 文本类型 | 断行点 |
|---|---|
| 菜单等不带标记的文本 | U+0089，字库里是接近零宽的空白字形 |
| 带标记的居中页 | `<CNTR>` |
| 带标记的非居中页 | `<END CNTR>` |
| 类型不确定的文本 | 分句标点后的空格 |

标点不会落在行首。专有名词列在 `locales/zh-CN/words.txt`，不会被拆开。

## 译文标记

译文文件用短标记代替常见的长标记，完整对照见 `tools/markup.py`。构建时会核对译文与原文的标记数量。

## 离线核对

构建脚本会检查资源编号、`Text.edb` 的条目是否少于原版、中文文本是否写入，以及文件列表是否完整。官方表格末尾的按键设置条目原版也不导出，不参与核对。
