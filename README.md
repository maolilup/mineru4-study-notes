# mineru4-study-notes

将 [MinerU 4](https://github.com/opendatalab/MinerU) 解析得到的课件、教材与技术文档整理为结构清晰、可追溯来源的中文 Markdown 学习笔记。

这是一个面向 AI 代理的 Skill（入口见 [SKILL.md](SKILL.md)）：**AI 负责翻译、重组与难点讲解，配套 Python 脚本负责来源提取、覆盖检查、PDF 原图收回与便携打包。**

![决策树学习笔记效果示例](assets/decision-tree-notes-demo.png)

## 特性

- **完整翻译与知识重组**：英文材料完整译为中文，代码、公式与专有术语保持原样；将 MinerU 解析拆散的跨页段落、列表与表格还原为连续的章节和阅读单元。
- **[文科教材与随堂选题](references/humanities.md)**。正文先讲清概念与原理，教材关键原句和整页图随文对照。随堂题分散到各节，精选时以覆盖全部知识点的最少题数为准，题量大时另附章末完整题库。
- **[理工科讲义](references/stem-lectures.md)**。先用小数字算出关键一步，解释结果后再写通式。默认读者会读程序，数学基础随用随补。仅在用户要求时做摸底提问。复核时先遮住图片、代码和公式读正文，再代入数字复算。
- **其他伴读材料**。从当前材料中选取 1–3 道短题评估熟悉程度，再按初级、中级或高级路径展开。可要求跳过提问。
- **图文整理、简略 PPT 补强与原图收回**：图片嵌入对应推理步骤并逐页核对原图（拒绝纯描图与图文错配，解释图中影响结论的关键关系）；针对信息残缺的提纲式 PPT，内置六维缺口诊断补齐逻辑断层且不发散超纲新枝；默认过滤无关封面署名、教学平台提示与纯装饰图标；MinerU 漏切的 PDF 矢量流程图或时序图可通过脚本按页裁剪收回原图，不使用易错位的 ASCII 字符画。
- **结构检查与便携交付**：脚本核对内容、公式、表格、代码与本地链接是否遗漏；交付时自动剥离内部追踪标记，将正文引用的图片整理到旁置 `images/`（可选打包为 ZIP），长文档支持轻量断点续写。

## 支持的输入

优先使用 **MinerU 4 导出的完整 ZIP** 或 **Structured Content**（`pages[].blocks[]` 结构），支持 PDF、DOCX、PPTX、EPUB、HTML 等 MinerU 4 原生解析格式：

| 输入类型 | 说明 |
|---|---|
| Structured Content（JSON / ZIP / 目录） | 直接支持，仅依赖 Python 标准库 |
| MiddleJson（`schema=docvortex.middle`，2.0） | 需在已安装 MinerU 4 SDK 的 Python 环境中运行；独立 PDF `middle_json.json` 不含图片字节，建议导出完整 ZIP |
| 原始文件（PDF / PPTX / DOCX 等） | 先通过本地 MinerU 4 环境导出完整 ZIP（如 `mineru-kit parse <file> -o <out.zip> --format zip`），再交给本技能处理 |
| 纯 Markdown | 直接进行文本伴读，不运行块级定位脚本 |

> 不支持旧版 MinerU 的 `model.json` / `content_list.json`；本技能不会自动安装模型或将文档上传至远程服务。

## 安装

仓库根目录即技能目录。将仓库克隆到代理使用的技能目录，保持 `SKILL.md`、`references/` 与 `scripts/` 的相对路径不变。以 `.codex/skills` 为例：

```powershell
git clone https://github.com/maolilup/mineru4-study-notes.git "$env:USERPROFILE\.codex\skills\mineru4-study-notes"
```

使用其他代理（如 Claude Code、Antigravity 等）时，替换为对应的 skills 目录即可。

## 使用示例

安装完成后，提供材料并说明范围与偏好即可：

- **英文教材**：`使用 mineru4-study-notes，将这份 MinerU 4 ZIP 的第 1–3 章整理为中文学习笔记，按章输出，保留原例题、公式、代码与图片。`
- **课程课件**：`使用 mineru4-study-notes，整理这份操作系统课件第 1 章。跳过提问，按初级路径写，重点讲清批处理与并发机制，最后打包为 ZIP。`
- **文科教材**：`按教材和题库写马原第一章。讲清矛盾双方的关系，用同一材料区分主要矛盾和矛盾的主要方面。教材原句与整页图随文放，随堂用最少的原题覆盖全部知识点，完整题库放章末。`
- **技术文档**：`使用 mineru4-study-notes，伴读指定小节。我熟悉 Python 但不了解并发，重点分析示例代码的执行顺序，并补充两道带解析的辨析题。`

## 输出结构

```text
学习笔记/
├── 第1章.md
├── 第2章.md
└── images/
    ├── 001.jpg
    └── 002.png
```

交付的阅读稿仅包含学习内容、必要页码与实际引用的图片（使用浅层相对路径，移动时一并保留 `images/` 即可）；核对稿、覆盖检查报告与进度快照存放在独立工作目录。

## 脚本一览

日常由代理按流程调用，也可单独运行（建议 Python 3.11+）：

| 脚本 | 用途 |
|---|---|
| `scripts/extract_document.py` | 从 MinerU 4 JSON/ZIP/目录提取带页码与块 ID 的来源包 |
| `scripts/prepare_sections.py` | 按范围切分小节供料，支持 `--overrides` 排除页眉、装饰图与噪声 |
| `scripts/render_pdf_pages.py` | 按页渲染并可选裁剪本地 PDF 为 PNG，收回 MinerU 漏切的矢量图与时序图 |
| `scripts/check_note_coverage.py` | 检查漏内容、漏资源与坏链接；自动放行表头翻译、同节合并与同节移图 |
| `scripts/select_questions.py` | 按人工核实的题目与知识点对应关系求最少题数，列出未覆盖项，见[输入示例](references/humanities.md) |
| `scripts/package_notes.py` | 移除内部追踪标记、整理旁置 `images/` 并校验打包 ZIP |
| `scripts/checkpoint_notes.py` | 保存与校验断点进度及文件哈希（支持 `--lightweight` 轻量模式） |
| `scripts/render_slides.py` | 导出 PPT 整页截图（支持 Windows PowerPoint COM 或跨平台 LibreOffice） |
| `scripts/embed_screenshots.py` | 按页码关联 PPT 截图与提取文本，生成核对预览 |

详细规范见 [SKILL.md](SKILL.md)、[教学与结构指南](references/teaching-and-structure.md) 与 [提取、检查与交付指南](references/pipeline-and-delivery.md)。

## 注意事项

- **运行环境**：核心脚本仅依赖 Python 标准库；`render_pdf_pages.py` 优先复用 MinerU 4 自带的 `pypdfium2`（可回退至 PyMuPDF / `pdftoppm`）；`render_slides.py` 需 PowerPoint COM 或 LibreOffice。
- **质量核对**：覆盖检查用于发现漏块、漏图与坏链接，不能替代人工校对译文与推导；关键公式、数值与图示细节建议对照原件抽查。
