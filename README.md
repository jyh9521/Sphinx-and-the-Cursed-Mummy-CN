# 《斯芬克斯与被诅咒的木乃伊》简体中文汉化

这是 PC 版 *Sphinx and the Cursed Mummy* 的简体中文补丁工程。补丁以模组方式加载，使用游戏自带的简体中文支持，不修改游戏目录里的文件。仓库里只有工具、译文和文档，补丁要用自己的正版游戏在本地生成。

**当前状态：测试版（实机验收未完成）。** 0.1.0 能启动并进入中文菜单，但文字破碎；0.1.1 文字正常，但菜单字号不一、选中光效和按键提示错位；0.1.2 字号一致，光效和“选定”仍然错位；新建游戏时还会弹出两次加载画面报错；0.1.3 改用英文原版的菜单排版重做，0.1.4 补上了中文加载画面，0.1.5 统一了译名并校对了全文，但 0.1.5 启动时报内存分配错误，进不了游戏，0.1.3 和 0.1.4 含同样的问题；0.1.6 已修正字库体积，还没有在游戏里复查，换行也有待检查。译文已按名词表通读校对一遍，还没有在游戏里逐句核对。

## 快速开始

生成补丁后（见下文“从源码构建”），把 `dist/` 里的压缩包解压到任意位置，双击 `启动中文版.cmd`。启动文件会自动查找 Steam 版和 GOG 版；找不到时，把游戏目录里的 `SphinxD_GL.exe` 拖到它上面。

解压路径最好只有英文字母、数字和空格，中文路径没有测试过。

## 覆盖范围

| 内容 | 状态 |
|---|---|
| 对话、菜单、提示、物品说明、斯芬克斯之书 | 已翻译，约 2300 条 |
| 中文字体 | 按原版字体逐一对应，共五套 |
| 标题图 | 保留英文标志，加中文副标题 |
| 片尾制作人员名单、开发用占位文本 | 保留英文 |
| 加载画面 | 保留英文标志，加中文副标题和提示 |
| 角色声音和影片 | 未改动。原版对话没有配音，角色只有叹气、嘟囔一类的短音 |

开发时使用 Steam 版。GOG 版只加入了自动查找，没有测试。

## 卸载

删除解压出来的文件夹即可。从 Steam 或 GOG 直接启动，仍是原版游戏。

## 从源码构建

需要：

- Windows，以及已安装的游戏
- 官方编辑工具（DLC *Authoring Tools*），安装后游戏目录里会有 `Tools` 文件夹
- Python 3.12 或更新版本
- 一个放有下列三个字体文件的文件夹：
  - `ZCOOLXiaoWei-Regular.ttf`（[站酷小薇体](https://github.com/google/fonts/tree/main/ofl/zcoolxiaowei)）
  - `ZhuqueFangsong-Regular.ttf`（[朱雀仿宋](https://github.com/TrionesType/zhuque)）
  - `NotoSerifSC[wght].ttf`（[思源宋体](https://github.com/google/fonts/tree/main/ofl/notoserifsc)）
- 空闲的盘符 `X:`，官方工具把路径写死在这个盘符上，构建时会临时映射，结束后解除

在仓库根目录执行，`<游戏目录>` 和 `<字体目录>` 换成实际路径：

```powershell
python -m pip install -r requirements.txt
python tools/build.py --game "<游戏目录>" --fonts "<字体目录>" --version 0.1.6
```

构建不到一分钟，结果在 `dist/`。脚本只读取游戏目录，中间文件都写在 `build/`。

## 参与翻译

译文在 `locales/zh-CN/text/`，每行依次是条目名、原文校验值和译文。原文可在官方工具的 `SphinxText.xls` 里按条目名查找。译名见 [名词表](docs/GLOSSARY.md)，改动译名时编辑 `locales/zh-CN/glossary.tsv`，构建时会核对译文是否一致，并禁止使用破折号，标记和换行的写法见 [技术记录](docs/FORMATS.md)。

实机检查的步骤见 [游戏内测试](docs/TESTING.md)。反馈问题时请附截图和所在场景。

## 许可与致谢

- 代码使用 [MIT 许可](LICENSE)，译文使用 [CC BY-SA 4.0](LICENSE-translations.md)。
- 补丁里的字形来自站酷小薇体、朱雀仿宋和思源宋体，均使用 SIL Open Font License 1.1。
- 游戏及其素材的权利归原权利人所有。补丁包含由官方工程导出的资源，公开分发前需要确认权利人的许可。
- 模组结构和启动参数参考了 [Swyter/sphinx-l10n](https://github.com/Swyter/sphinx-l10n) 与官方维基。
