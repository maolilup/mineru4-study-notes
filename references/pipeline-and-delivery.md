# 提取、检查与交付指南

本指南说明 MinerU 4 输入契约、配套脚本参数、覆盖检查规则、便携交付、工作快照与 PDF/PPT 原图收回工具。所有核心脚本仅使用 Python 标准库（仅 `MiddleJson` 转换需已安装的 MinerU 4 SDK，`render_pdf_pages.py` 需 `pypdfium2` / PyMuPDF / `pdftoppm`，`render_slides.py` 需 PowerPoint COM 或 LibreOffice）。

---

## 一、MinerU 4 输入与提取 (`extract_document.py`)

### 多章资料盘点

对照课程大纲和用户指定范围，在约定的资料目录核对原始课件、同题 PDF、各批次 ZIP 内的文档、配套案例和实验。按章记录来源名称、页数、版本及缺口。解析包里没有 PPTX，只能说明该包未含源文件。另查同名 PDF、雨课堂导出页和其他批次，确认哪些有原页、哪些仅有文字或局部切图。

发现章号跳跃时区分大纲本身跳号、原件暂未找到、解析漏页、笔记漏写。及时告知用户缺口、检查范围和影响，保留原编号并继续不受影响的章节。不要据缺号推断教师未讲，也不要自行补造整章。交付前再核对一次，尤其是中途补交的材料。


支持 MinerU 4 导出的 Structured Content JSON、MiddleJson（`schema=docvortex.middle`，Protocol 2.0）、ZIP 或解压目录；覆盖 PDF、DOCX、PPTX 以及 EPUB、HTML、OFD、XLSX/CSV/TSV、OpenDocument 等 MinerU 4 原生解析格式。

- **获取完整 ZIP**：仅有原始文件时，用用户现有环境执行 `mineru-kit parse <file> -o <out.zip> --format zip`（或 SDK `ParseResult.save()`）。
- **常见误区**：
  - `mineru parse --json` 输出的是文档库 CLI 响应（`{"parse": ..., "content": ...}`），不是 `MiddleJson`，脚本会直接报错提示改用 ZIP 导出。
  - 独立导出的 PDF `middle_json.json` 会按 MinerU 4 约定省略 `image_base64`；若视觉块或无文本公式块缺少图片素材，`manifest.json` 会在 `warnings` 中明确告警，此时应优先使用完整 ZIP。
  - 同目录同时存在 `structured_content.json` / `*_structured_content.json` 与 `middle_json.json` / `*_middle*.json` 时自动优先 Structured Content；`docvortex.model` 自动跳过。

```powershell
python <skill-dir>/scripts/extract_document.py --src <JSON_OR_ZIP_OR_DIR> --out <pack-dir> [--document <rel.json>] [--overwrite]
```

默认要求 `--out` 为空或不存在；重新提取覆盖时加 `--overwrite`（禁止与 `--src` 重叠）。

### 来源包产物

| 文件 | 用途 |
|---|---|
| `manifest.json` | 文档身份 `source_id`、页数、原页号（零基 `page_idx`，展示页码 `+1`）、块类型统计、`is_full_document`、warnings |
| `document.json` | 规范化后的 Structured Content，保留 `metadata` / `extensions` |
| `blocks.json` | 全量源块（按源顺序），附加稳定 `block_id`（`{sha16}:p{page_idx}:b{ordinal}`）与候选 `section_id` |
| `headings.json` | 候选标题树与推断依据（`chapter-number` / `section-number` / `unverified-source-level`） |
| `assets.json` / `assets/` | 本地提取的图片、表格和公式截图；外链 URL 原样保留不下载 |
| `tables.json` / `code.json` / `equations.json` | 按类索引的原始表格、代码块与公式 |
| `reading.md` | 全本源顺序阅读视图（日常写作按小节准备，不直接整本加载） |

---

## 二、小节供料准备 (`prepare_sections.py`)

```powershell
python <skill-dir>/scripts/prepare_sections.py --pack <pack-dir> --start <start-block-id> [--end <exclusive-block-id>] --out <section-pack> --notes-dir <notes-dir> [--overrides <json>] [--resource-overrides <json>] [--overwrite]
```

- 生成 `sections.json`（格式 `mineru4-section-pack/1`，保留源块的 `continues_prev` 续段标记）、`sections/001.md` 等有序供料文件，以及 `resources.json`（传 `--notes-dir` 时自动为每条资源计算相对写作目录的 `note_images[].markdown`）。
- **页眉去重与噪声/装饰图/截图已覆盖资源排除（`--overrides`）**：重复标题仅在同时满足“已出现、当前祖先、位于页顶 `bbox[1] < 0.10`、存在同名 `header` 块”时自动归为 `running_header`；其余重复标题保留并提示 `ambiguous_title`。可传 `--overrides` JSON（`{"<block_id>": "heading" | "running_header" | "decorative" | "noise" | "slide_covered"}`）显式修正：
  - `heading` / `running_header`：强制认定为小节标题或重复页眉（后者可用于标题块与普通文本行）；
  - `decorative`：纯装饰图标、校徽、问号小人、重复标题/人名切块、箭头碎片、损坏的 `wmf-emf` SVG 等无关图片块，排除后不计入 `expected` 与 `resources.json`；
  - `noise`：封面/页眉中的学校、主讲人姓名、班级代码、教学软件版本提示（如雨课堂提示）等无关文本或封面标题，排除后不进入正文也不触发覆盖检查缺漏；
  - `slide_covered`：**仅限资源块**（`image` / `chart` / `equation` / `code` / `table`，禁止用于 `text` 等正文块），专用于 PPTX 整页截图模式下“已由本节嵌入的整页 PNG 清晰完整呈现、无需在正文重复贴切片图或重复抄表”的局部资源块，排除原因在 `sections.json` 的 `excluded` 中留痕可查。
- **资源异常与 `--resource-overrides`**：`sections.json` 的 `issues` 会提示表注/类型冲突、公式混代码语法、无围栏代码、跨页相邻代码及空资源。回看原页后可传 `--resource-overrides` JSON 修正供料分类（目标限于 `image`/`chart`/`equation`/`code`/`table`，每项提供 `type`、`reason`、`evidence`；不可与已排除的 `running_header`/`decorative`/`noise` 块冲突）。

---

理工科按[讲义标准](stem-lectures.md)逐节核稿。slide_covered 只豁免重复嵌入局部资源，正文仍须独立解释该页知识并写出核心公式。保留章首大题速答、原图顺序、原例题位置、实验代码与结果。

## 三、覆盖检查 (`check_note_coverage.py`)

```powershell
python <skill-dir>/scripts/check_note_coverage.py --sections <section-pack> --notes <ch1.md> <ch2.md> --strict [--layout-review <json>] [--report <coverage.json>]
```

`--notes` 按章节阅读顺序显式传入**含 `<!-- block_id=... -->` 标记的定稿核对稿**（不要传已去标记的阅读稿）。

### 阻断项（退出码非零）
- **漏内容 / 空占位（`missing`）**：范围内源块无标记、末尾孤立空标记、删去正文仅借图片占位（非资源块必须包含实际文字）。
- **漏资源（`missing`）**：资源块既无对应原图/同字节副本，也无非空实际材料（公式需非空 `$$...$$` / `\[...\]`，代码需非空围栏，表格需含表头分隔行的 Markdown 表格或含行的 HTML 表格；仅写文字概述或空围栏仍报错）。
- **坏链接与越界（`broken_links` / `out_of_scope`）**：本地相对链接失效或出现范围外标记。
- **`--strict` 结构错误**：重复标记（`duplicate_markers`）、跨节或正文乱序（`source_order_issues`）、非法空直接区域（如跨类型混并）。

### 自动放行项（不阻断退出码）
- **翻译表头 / 合理改写排版**：表格、公式、代码只要保留了非空实际材料，差异记入 `needs_review` 供复读核对，不导致检查失败。
- **同节相邻段落或同类资源合并**：连续放置多个相邻正文块标记（含中间仅隔着移动图片的续段）共享正文，或相邻同类 `code`/`table`/`equation` 块合并，自动记为 `adjacent_merges`（`mode: "auto_adjacent"`）。注意标题块（`title`/`paragraph_title`）与正文块（`text`/`list`）不可无内容叠放合并：应将标题块 `block_id` 放在 `###`/`####` 标题行上方（由标题充当其内容），将正文块 `block_id` 放在标题行下方、解释段落上方。
- **同一节内移动图片/图表**：`image`/`chart` 块在本节标题之后的任意步骤间移动，自动记入 `same_section_image_moves`。

仅在确需**跨节调序**（例如把 PPT 原片夹在中间页的随堂测验块后移至所属 `###` 节尾与外部题库归拢）或**跨类型合并**时，才按需传 `--layout-review`（`mineru4-layout-review/1`，含 `source_id` 及带 `reason`/`evidence` 的 `merged_blocks` 或 `order_adjustments`）。

---

## 四、便携阅读稿与打包 (`package_notes.py`)

```powershell
python <skill-dir>/scripts/package_notes.py --notes <audit-ch1.md> <audit-ch2.md> --sections <section-pack> --reader-copy --out <delivery-dir> --manifest <work/portable.json> [--zip <delivery.zip>] [--overwrite]
```

- 生成扁平阅读目录（根目录为原名 Markdown，旁置 `images/001.jpg` 等去重后的浅层图片）及可选 ZIP（自动校验 CRC 与归档内链接）。
- `--reader-copy` 移除独立行的 `block_id` / `page_idx` 注释（保留代码块内的同形示例文本），源核对稿不变。
- 支持行内 Markdown 链接/图片、引用式链接/图片定义（`[id]: path`）及 HTML `img/src`、`a/href`；相对路径中的反斜杠自动规范化为 `/`；Windows 绝对盘符路径、`file:` URL 及包外本地附件会明确报错。
- 重跑覆盖时传 `--overwrite`（仍禁止覆盖源包或输入核对稿，manifest 与 ZIP 须位于成品目录外）。

---

## 五、断点续作 (`checkpoint_notes.py`)

长任务中断前准备 `progress.json`（含 `next_block_id` 与 `pending_items` 数组，可选记录 `source_review` / `teaching_review` 范围）：

```powershell
# 轻量快照（推荐：只记录进度与文件哈希，不重复拷贝图片/笔记字节）
python <skill-dir>/scripts/checkpoint_notes.py create --sections <section-pack> --notes <ch1.md> --progress <work/progress.json> --out <work/ckpt> --lightweight --overwrite

# 完整字节快照（省略 --lightweight 则同时复制文件到 files/）
python <skill-dir>/scripts/checkpoint_notes.py create --sections <section-pack> --notes <ch1.md> --progress <work/progress.json> --records <work/coverage.json> --out <work/ckpt_full>

# 续作前校验当前文件与源包哈希
python <skill-dir>/scripts/checkpoint_notes.py verify --checkpoint <work/ckpt> --current
```

---

## 六、PDF 原图收回与 PPT 整页截图 (`render_pdf_pages.py` / `render_slides.py` / `embed_screenshots.py`)

### 收回 PDF 漏切矢量图 (`render_pdf_pages.py`)

当 MinerU（如 `flash` 模式）未把 PDF 页面中的矢量流程图、结构图或时序图单独切出时，直接收回原页清晰 PNG（不要手绘脆弱的 ASCII 字符画）：

```powershell
python <skill-dir>/scripts/render_pdf_pages.py --pdf <source.pdf> --pages 6,26 --out <work/recovered_pages> --dpi 150 [--crop 0.04,0.18,0.96,0.92] [--notes-dir <work/notes>] [--overwrite]
```

- `--pages` 接受 1 基页码列表或区间（如 `6,26`、`10-12`），输出 `page_026.png` 及清单 `pages.json`。
- `--crop x0,y0,x1,y1` 可选（归一化 `[0, 1]` 坐标，需 Pillow），用于裁去页眉页脚只保留图示区域。
- `--notes-dir` 会自动在 `pages.json` 中生成可直接复制进核对稿的相对 Markdown 图片链接；后续运行 `package_notes.py` 时会自动将其一并拷贝到交付目录的 `images/`。
- 后端默认按 `pypdfium2`（MinerU 4 环境已自带）→ `PyMuPDF` → `pdftoppm` 自动选择。

### PPT 整页截图与关联 (`render_slides.py` / `embed_screenshots.py`)

```powershell
python <skill-dir>/scripts/render_slides.py --src <deck.pptx> --out <work/screenshots/deck> --dpi 120 [--backend auto|powerpoint|libreoffice] [--overwrite]
python <skill-dir>/scripts/embed_screenshots.py --pack <source-pack> --screenshots <work/screenshots/deck> --out <work/preview> [--overwrite]
```

- `render_slides.py` 默认 `--backend auto`：Windows 且装有 `pywin32` + PowerPoint 时用 PowerPoint COM，否则自动回退到 LibreOffice（`soffice`）+ `pypdfium2` / PyMuPDF / `pdftoppm`，并直接从 PPTX XML 提取每页文字。**处理 PPTX 课件来源时，必须在写正文前运行本脚本导出整页 PNG**，并在对应 `###`/`####` 知识点正文后嵌入相对路径（后续 `package_notes.py` 会自动将其拷贝进交付目录的 `images/`）。
- `embed_screenshots.py` 按原始零基 `page_idx` 关联同一课件的提取包与截图，生成材料预览（`notes.md`/`notes.html`/`mapping.json`），用于逐页核对定位，不可替代最终学习笔记。

---

### 雨课堂等平台导出的幻灯片 PDF

按内容识别课件。若 PDF 每页承载一张幻灯片，按课件的图文单元组织，使用 PDF 原页恢复或提取完整内嵌幻灯片。核对文字、公式和叠加标注是否都在内嵌图中，缺层时改用整页渲染。普通书籍 PDF 仍按原文和必要图表处理。

- 将原始页码对应到正文主题与图片。按完整课件要求保留每张实质页，纯封面、纯目录、纯分节过渡、致谢和确认完全相同的重复页可略去，用户另有要求时从其要求。标题相同不能认定为重复；逐步出现的推导、质心移动、样本换色或参数变化都要保留。记录未嵌入页及理由，核对总页数。
- 按版式检查平台页眉页脚、导出标记、页码和院系信息。避免全章套用同一裁切高度。重点看最上行标题、最下行公式、代码缩进、坐标标签和流程图终点。与内容齐平时只处理无关区域，无法安全裁掉就保留内容。原件不改。
- 以整页替换碎图前核实每张旧图都已被覆盖。独立实验图、不同版本的结果和必要的清晰局部图继续保留。只在脚本支持且已确认完整覆盖的资源上使用覆盖标记，不为通过检查把知识内容标成装饰。

## 七、交付前核对要点

文科教材按[文科教学与选题指南](humanities.md)逐组核实正文、引文、印刷页码和整页图。节引不等于删掉知识点，保留核对稿中的来源对应，不能把实质正文标成噪声或用截图充当文字。纯 Markdown 修订按原材料核对，不虚构块标记。

精选题在工作目录运行 `python <skill-dir>/scripts/select_questions.py <work>/questions.json`。只在输入对应关系正确、返回码为 0 且阅读稿中的随堂题与选定方案一致时，确认该范围的最少题数。返回码 1 表示有未覆盖知识点，2 表示输入错误。中断或仅用贪心选择时不得声称已证明最少。章末题库逐题核对原资料。核对稿中同一原题的来源块只标一次，另一次展示按题号核实，不能复制块标记。选题映射和检查结果不随阅读稿打包。

机械脚本只负责发现缺项、坏链接与结构异常，最终交付仍需区分并确认四件事（工作记录留在工作目录，不写入成品正文）：
1. **结构覆盖**：定稿核对稿已过 `check_note_coverage.py --strict`，阅读稿由其经 `--reader-copy` 生成且无残留内部标记。
2. **资源与视觉洁净**：核查报告中的 `needs_review`、`resource_anomalies` 与本地/ZIP 图片引用；确认已过滤无关机构/主讲人/教学软件提示与装饰图标，无空格对齐的 ASCII 字符画，无浏览器无法渲染的 MinerU `wmf-emf` 包装 `.svg`，无残留原始 HTML `<table>` 标签；文科教材原页与对应原句紧邻，其他含配图的 `###`/`####` 均严格封闭为“标题 → 解释文字（指代‘下图’） → 配图”（无同标题下文图夹心交替、无零正文直接贴图、无描红框/纯描图、无把硬核原理硬挂在无关梗图上，也无为改讲法打乱原课件页序导致的图文隔断），随堂题已按知识点分散到所属 `###` 节尾且未塞进表格，题量大时章末另有完整题库，正文无 AI 自问自答、生硬类比、内部定档词及 `（伴读总结）` 等括号元标签。
3. **来源复读**：对照原小节确认条件、例子、公式、代码与脚注未漏译或失真（仅抽查时如实标出抽查范围）。
4. **讲解复读**。理工科先遮去题解、图、代码与全部公式，独立读正文。再确认小数值代入与结果解释出现在通式前，复算并改变一个条件。教学复核、来源覆盖、渲染检查单独报告，未做的项目注明。其他通用检查：按[教学指南的跳读检查](teaching-and-structure.md#跳读检查)复查章首和后续新概念：确认大节先搭骨架与动机再拆零件，说明图中影响结论的关键关系，简略 PPT 已按六维缺口补齐本课断层且未发散超纲新枝，多对象对比已落成 Markdown 表格，图文在推理步骤中有效衔接、决定结果的中间过程与原文结论连通。

### 阅读器实测与交付范围

- 面向特定阅读器时用其实际 Markdown 和数学渲染配置检查定稿。多行对齐公式使用目标支持的独立块，避免用单个 `$` 包住跨行 `aligned`。长公式在等号或运算符处合理分行，保留原含义。单独检查表格内公式、下标、矩阵与转义符。
- 桌面与窄屏分别确认数学字体已加载，滚动到延迟渲染区域，检查解析错误、残留定界符或 TeX 命令、表格错列、截断与整页横向溢出。排除代码和刻意展示的源码。局部滚动需实际能读到末端。按章比对预期与实际公式及图片，抽看密集页的文字可读性。资源路径存在、图片能解码、读者能看清是三项不同检查。
- 打包前逐一核对正文引用和实际交付清单。检查 ZIP 内相对路径、个人信息和用户排除的附件。排除的文件不随目录打包，移除失效下载链接和“随稿附送”等承诺；若读者自备数据且用户要求不留说明，保留必要的实验文件名与读取逻辑即可。
- 只有用户已授权发布时才进行线上更新。发布后用新会话检查实际公开版本，区分本地预览与线上结果。图片失败时定位到页面和资源，单独复测并记录仍未解决的项。缺少目标环境时说明已完成的静态或本地检查，不能声称线上渲染通过。
