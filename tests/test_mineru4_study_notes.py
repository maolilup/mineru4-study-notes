"""Regression tests for mineru4-study-notes scripts."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = REPO_ROOT / 'scripts'
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import check_note_coverage as cov
import checkpoint_notes as ckpt
import embed_screenshots as emb
import extract_document as ext
import package_notes as pkg
import prepare_sections as prep
import render_pdf_pages as rpdf
import render_slides as rslides

PNG_1X1 = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\rIDATx\x9cc`\x00\x00'
    b'\x00\x02\x00\x01\xe2!\xbc3\x00\x00\x00\x00IEND\xaeB`\x82'
)
PNG_1X1_ALT = (
    b'\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
    b'\x08\x06\x00\x00\x00\x1f\x15\xc4\x89\x00\x00\x00\x0eIDATx\x9cc\xf8\x0f'
    b'\x00\x01\x01\x01\x00\x18\xdd\x8d\xb4\x00\x00\x00\x00IEND\xaeB`\x82'
)


def make_fixture(root: Path):
    """Create a multi-section MinerU 4 Structured Content ZIP and prepare a section pack."""
    src_zip = root / 'source.zip'
    doc = {
        'metadata': {'file_suffix': 'pdf', 'producer': {'name': 'mineru', 'version': '4.3.0'}},
        'extensions': {'mineru': {'tier': 'standard', 'parse_mode': 'txt'}},
        'is_full_document': True,
        'pages': [
            {
                'page_idx': 0,
                'blocks': [
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.1 Entropy and Splits'},
                    {'type': 'text', 'content': 'First paragraph introduces entropy.'},
                    {'type': 'image', 'content': '', 'image_source': 'images/fig1.png',
                     'captions': [{'content': 'Figure 1: Decision tree'}]},
                    {'type': 'text', 'content': 'Second paragraph continues the idea.', 'continues_prev': True},
                    {'type': 'table', 'content': '| Area (ha) | Species |\n| --- | --- |\n| 10 | Pine |',
                     'captions': [{'content': 'Table 1: Site summary'}]},
                    {'type': 'equation', 'content': 'H(X) = -\\sum p_i \\log_2 p_i'},
                    {'type': 'code', 'content': '```python\ndef part1():\n    return 1\n```'},
                ],
            },
            {
                'page_idx': 1,
                'blocks': [
                    {'type': 'code', 'content': '```python\ndef part2():\n    return 2\n```'},
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.2 Next Topic'},
                    {'type': 'text', 'content': 'Section two intro text.'},
                    {'type': 'image', 'content': '', 'image_source': 'images/fig2.png',
                     'captions': [{'content': 'Figure 2: Pruning curve'}]},
                    {'type': 'table', 'content': '<table><tr><th>Metric</th><th>Value</th></tr><tr><td>Acc</td><td>0.95</td></tr></table>'},
                ],
            },
        ],
    }
    with zipfile.ZipFile(src_zip, 'w') as zf:
        zf.writestr('structured_content.json', json.dumps(doc, ensure_ascii=False))
        zf.writestr('images/fig1.png', PNG_1X1)
        zf.writestr('images/fig2.png', PNG_1X1_ALT)

    pack_dir = root / 'pack'
    manifest = ext.extract(src_zip, pack_dir)
    blocks = json.loads((pack_dir / 'blocks.json').read_text(encoding='utf-8'))
    sec_dir = root / 'sections'
    notes_dir = root / 'notes'
    notes_dir.mkdir()
    prep.prepare(pack_dir, sec_dir, blocks[0]['block_id'], None, notes_dir=notes_dir)
    resources = {r['block_id']: r for r in json.loads((sec_dir / 'resources.json').read_text(encoding='utf-8'))}
    return manifest['source_id'], pack_dir, sec_dir, notes_dir, blocks, resources


def run_cov_cli(sec_dir: Path, note_path: Path, strict: bool = True):
    cmd = [sys.executable, str(SCRIPTS_DIR / 'check_note_coverage.py'),
           '--sections', str(sec_dir), '--notes', str(note_path)]
    if strict:
        cmd.append('--strict')
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8')
    return proc.returncode, json.loads(proc.stdout)


class CoverageRegressionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.sid, self.pack, self.sec, self.notes_dir, self.blocks, self.res = make_fixture(self.root)
        self.ids = [b['block_id'] for b in self.blocks]
        # ids map:
        # 0: H1 (1.1), 1: text1, 2: img1, 3: text2, 4: table1 (md), 5: eq1, 6: code1
        # 7: code2, 8: H2 (1.2), 9: text3, 10: img2, 11: table2 (html)
        self.img1_md = self.res[self.ids[2]]['note_images'][0]['markdown']
        self.img2_md = self.res[self.ids[10]]['note_images'][0]['markdown']

    def tearDown(self):
        self.tmp.cleanup()

    def write_note(self, body: str, name: str = 'ch1.md') -> Path:
        p = self.notes_dir / name
        p.write_text(body, encoding='utf-8')
        return p

    def test_translated_headers_merged_paragraphs_and_same_section_image_move_pass_strict(self):
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂

<!-- block_id={self.ids[1]} -->
<!-- block_id={self.ids[3]} -->
这里将相邻两段自然合并为一段完整中文译文，先介绍熵的概念并承接后续说明。

<!-- block_id={self.ids[2]} -->
在需要观察树结构的位置引入原图：
{self.img1_md}

<!-- block_id={self.ids[4]} -->
| 面积（公顷） | 树种 |
| --- | --- |
| 10 | 松树 |

<!-- block_id={self.ids[5]} -->
$$
H(X) = -\\sum_i p_i \\log_2 p_i
$$

<!-- block_id={self.ids[6]} -->
<!-- block_id={self.ids[7]} -->
```python
def part1():
    return 1

def part2():
    return 2
```

<!-- block_id={self.ids[8]} -->
## 1.2 下一主题

<!-- block_id={self.ids[10]} -->
先看剪枝曲线图：
{self.img2_md}

<!-- block_id={self.ids[9]} -->
第二节的导言正文。

<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 0, f'Expected exit 0, got report: {json.dumps(report, ensure_ascii=False)}')
        self.assertTrue(report['check_passed'])
        self.assertEqual(report['missing'], [])
        self.assertEqual(report['broken_links'], [])
        self.assertEqual(report['source_order_issues'], [])
        # Translated tables and reformatted equation should be listed in needs_review without blocking
        review_ids = {item['block_id'] for item in report['needs_review']}
        self.assertIn(self.ids[4], review_ids)
        self.assertIn(self.ids[11], review_ids)
        # Same-section image moves recorded transparently
        moved_ids = {item['block_id'] for item in report['same_section_image_moves']}
        self.assertIn(self.ids[2], moved_ids)
        self.assertIn(self.ids[10], moved_ids)
        # Adjacent merges auto-accepted
        self.assertTrue(all(m['accepted'] and m['mode'] == 'auto_adjacent' for m in report['adjacent_merges']))

    def test_missing_content_fails(self):
        # Omit text3 (ids[9]) completely
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[1]} -->
第一段。
<!-- block_id={self.ids[2]} -->
{self.img1_md}
<!-- block_id={self.ids[3]} -->
第二段。
<!-- block_id={self.ids[4]} -->
| 面积 | 树种 |
| --- | --- |
| 10 | 松树 |
<!-- block_id={self.ids[5]} -->
$$H(X) = -\\sum p_i \\log_2 p_i$$
<!-- block_id={self.ids[6]} -->
```python
def part1():
    return 1
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        self.assertIn(self.ids[9], {m['block_id'] for m in report['missing']})

    def test_deleted_prose_borrowing_image_fails(self):
        # Delete prose of ids[1] and merge marker onto image-only body of ids[2]
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[1]} -->
<!-- block_id={self.ids[2]} -->
{self.img1_md}
<!-- block_id={self.ids[3]} -->
第二段。
<!-- block_id={self.ids[4]} -->
| 面积 | 树种 |
| --- | --- |
| 10 | 松树 |
<!-- block_id={self.ids[5]} -->
$$H(X) = -\\sum p_i \\log_2 p_i$$
<!-- block_id={self.ids[6]} -->
```python
def part1():
    return 1
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[9]} -->
第二节正文。
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        self.assertIn(self.ids[1], {m['block_id'] for m in report['missing']})

    def test_missing_resources_summary_only_and_empty_fences_fail(self):
        # Replace image1 with text, table1 with summary text, equation with empty $$, code with empty fence
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[1]} -->
第一段。
<!-- block_id={self.ids[2]} -->
这里原本有一张图，略。
<!-- block_id={self.ids[3]} -->
第二段。
<!-- block_id={self.ids[4]} -->
表 1 展示了面积与树种的总体趋势。
<!-- block_id={self.ids[5]} -->
$$   $$
<!-- block_id={self.ids[6]} -->
```python
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[9]} -->
第二节正文。
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        missing_ids = {m['block_id'] for m in report['missing']}
        for rid in (self.ids[2], self.ids[4], self.ids[5], self.ids[6]):
            self.assertIn(rid, missing_ids)

    def test_broken_local_link_fails(self):
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[1]} -->
第一段，参见 [不存在的章节](missing_chapter.md)。
<!-- block_id={self.ids[2]} -->
{self.img1_md}
<!-- block_id={self.ids[3]} -->
第二段。
<!-- block_id={self.ids[4]} -->
| 面积 | 树种 |
| --- | --- |
| 10 | 松树 |
<!-- block_id={self.ids[5]} -->
$$H(X) = -\\sum p_i \\log_2 p_i$$
<!-- block_id={self.ids[6]} -->
```python
def part1():
    return 1
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[9]} -->
第二节正文。
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        self.assertEqual(len(report['broken_links']), 1)

    def test_cross_section_image_move_fails_strict(self):
        # Move section 1's image (ids[10]) into section 0 (before H2 ids[8])
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[1]} -->
第一段。
<!-- block_id={self.ids[2]} -->
{self.img1_md}
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[3]} -->
第二段。
<!-- block_id={self.ids[4]} -->
| 面积 | 树种 |
| --- | --- |
| 10 | 松树 |
<!-- block_id={self.ids[5]} -->
$$H(X) = -\\sum p_i \\log_2 p_i$$
<!-- block_id={self.ids[6]} -->
```python
def part1():
    return 1
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[9]} -->
第二节正文。
<!-- block_id={self.ids[11]} -->
| 指标 | 数值 |
| --- | --- |
| 准确率 | 0.95 |
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        self.assertTrue(len(report['source_order_issues']) >= 1)

    def test_prose_order_inversion_and_trailing_empty_marker_fail_strict(self):
        # Swap text2 (ids[3]) before text1 (ids[1]) and leave ids[11] empty at EOF
        note = self.write_note(f"""
<!-- block_id={self.ids[0]} -->
## 1.1 熵与分裂
<!-- block_id={self.ids[3]} -->
第二段被提前到了第一段前面。
<!-- block_id={self.ids[1]} -->
第一段。
<!-- block_id={self.ids[2]} -->
{self.img1_md}
<!-- block_id={self.ids[4]} -->
| 面积 | 树种 |
| --- | --- |
| 10 | 松树 |
<!-- block_id={self.ids[5]} -->
$$H(X) = -\\sum p_i \\log_2 p_i$$
<!-- block_id={self.ids[6]} -->
```python
def part1():
    return 1
```
<!-- block_id={self.ids[7]} -->
```python
def part2():
    return 2
```
<!-- block_id={self.ids[8]} -->
## 1.2 下一主题
<!-- block_id={self.ids[9]} -->
第二节正文。
<!-- block_id={self.ids[10]} -->
{self.img2_md}
<!-- block_id={self.ids[11]} -->
""")
        rc, report = run_cov_cli(self.sec, note, strict=True)
        self.assertEqual(rc, 1)
        self.assertFalse(report['check_passed'])
        self.assertTrue(len(report['source_order_issues']) >= 1)
        self.assertIn(self.ids[11], {m['block_id'] for m in report['missing']})


class UpstreamCompatAndPackagingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_extract_prefixed_dedup_and_assetless_warning_and_overwrite(self):
        in_dir = self.root / 'input'
        in_dir.mkdir()
        sc = {
            'is_full_document': True,
            'pages': [{
                'page_idx': 0,
                'blocks': [
                    {'type': 'doc_title', 'level': 1, 'content': 'Chapter 1 Test'},
                    {'type': 'equation', 'content': '$$\nx = 1\n$$'},
                    {'type': 'image', 'content': ''},
                ],
            }],
        }
        mj = {
            'schema': 'docvortex.middle',
            'schema_version': '2.0',
            'is_full_document': True,
            'pages': [{'page_idx': 0, 'blocks': []}],
        }
        model = {
            'schema': 'docvortex.model',
            'schema_version': '2.0',
            'pages': [],
        }
        (in_dir / 'doc_structured_content.json').write_text(json.dumps(sc), encoding='utf-8')
        (in_dir / 'doc_middle.json').write_text(json.dumps(mj), encoding='utf-8')
        (in_dir / 'model_output.json').write_text(json.dumps(model), encoding='utf-8')

        out_dir = self.root / 'pack'
        manifest = ext.extract(in_dir, out_dir)
        self.assertEqual(manifest['source_member'], 'doc_structured_content.json')
        self.assertTrue(any('no image assets' in w for w in manifest['warnings']))
        reading = (out_dir / 'reading.md').read_text(encoding='utf-8')
        self.assertNotIn('$$$$\n', reading)
        self.assertEqual(reading.count('$$'), 2)

        # Without overwrite fails; with overwrite succeeds
        with self.assertRaises(ValueError):
            ext.extract(in_dir, out_dir, overwrite=False)
        manifest2 = ext.extract(in_dir, out_dir, overwrite=True)
        self.assertEqual(manifest2['blocks'], 3)

    def test_extract_rejects_cli_parse_json_with_clear_message(self):
        cli_json = self.root / 'cli_resp.json'
        cli_json.write_text(json.dumps({'parse': {'status': 'done'}, 'content': {'content': 'hi'}}), encoding='utf-8')
        with self.assertRaises(ValueError) as ctx:
            ext.extract(cli_json, self.root / 'out')
        self.assertIn('mineru parse --json', str(ctx.exception))

    def test_prepare_continues_prev_and_overwrite(self):
        _, pack_dir, sec_dir, notes_dir, blocks, _ = make_fixture(self.root)
        sec_json = json.loads((sec_dir / 'sections.json').read_text(encoding='utf-8'))
        continues = [x for x in sec_json['expected'] if x.get('continues_prev')]
        self.assertEqual(len(continues), 1)
        self.assertEqual(continues[0]['block_id'], blocks[3]['block_id'])

        with self.assertRaises(ValueError):
            prep.prepare(pack_dir, sec_dir, blocks[0]['block_id'], None, notes_dir=notes_dir, overwrite=False)
        res = prep.prepare(pack_dir, sec_dir, blocks[0]['block_id'], None, notes_dir=notes_dir, overwrite=True)
        self.assertEqual(len(res['expected']), len(blocks))

    def test_package_reference_links_backslashes_and_overwrite(self):
        _, _, sec_dir, notes_dir, blocks, res = make_fixture(self.root)
        img1_rel = res[blocks[2]['block_id']]['note_images'][0]['path'].replace('/', '\\')
        img2_rel = res[blocks[10]['block_id']]['note_images'][0]['path']
        note = notes_dir / 'ch1.md'
        note.write_text(
            f'<!-- block_id={blocks[0]["block_id"]} -->\n'
            '## 第一章\n\n'
            f'![图1][fig1]\n\n'
            f'![图2](<{img2_rel}>)\n\n'
            f'[fig1]: {img1_rel}\n',
            encoding='utf-8',
        )
        out_dir = self.root / 'delivery'
        manifest = self.root / 'portable.json'
        zip_path = self.root / 'delivery.zip'
        result = pkg.package([note], out_dir, manifest, archive=zip_path, sections=sec_dir, reader_copy=True)
        self.assertEqual(len(result['images']), 2)
        delivered = (out_dir / 'ch1.md').read_text(encoding='utf-8')
        self.assertNotIn('block_id=', delivered)
        self.assertIn('![图2](<images/001.png>)', delivered)
        self.assertIn('[fig1]: images/002.png', delivered)
        self.assertTrue(zip_path.is_file())

        # Re-running without overwrite fails; with overwrite succeeds
        with self.assertRaises(ValueError):
            pkg.package([note], out_dir, manifest, archive=zip_path, sections=sec_dir, reader_copy=True, overwrite=False)
        result2 = pkg.package([note], out_dir, manifest, archive=zip_path, sections=sec_dir, reader_copy=True, overwrite=True)
        self.assertEqual(result2['zip']['checked_local_links'], 2)

    def test_checkpoint_lightweight_full_verify_and_overwrite(self):
        _, _, sec_dir, notes_dir, blocks, res = make_fixture(self.root)
        img1_md = res[blocks[2]['block_id']]['note_images'][0]['markdown']
        note = notes_dir / 'ch1.md'
        note.write_text(f'<!-- block_id={blocks[0]["block_id"]} -->\n# 第一章\n\n{img1_md}\n', encoding='utf-8')
        prog = self.root / 'progress.json'
        prog.write_text(json.dumps({
            'next_block_id': blocks[1]['block_id'],
            'pending_items': ['继续翻译第二段'],
        }, ensure_ascii=False), encoding='utf-8')

        # Lightweight checkpoint: no files/ directory copied, verify --current passes
        ckpt_dir = self.root / 'ckpt'
        created = ckpt.create(sec_dir, [note], prog, ckpt_dir, lightweight=True)
        self.assertTrue(created['lightweight'])
        self.assertFalse((ckpt_dir / 'files').exists())
        v1 = ckpt.verify(ckpt_dir, current=True)
        self.assertTrue(v1['hashes_match'])

        # Overwrite with full checkpoint without overwrite fails; with overwrite succeeds
        with self.assertRaises(ValueError):
            ckpt.create(sec_dir, [note], prog, ckpt_dir, overwrite=False, lightweight=False)
        created_full = ckpt.create(sec_dir, [note], prog, ckpt_dir, overwrite=True, lightweight=False)
        self.assertFalse(created_full['lightweight'])
        self.assertTrue((ckpt_dir / 'files').is_dir())
        self.assertTrue(ckpt.verify(ckpt_dir, current=True)['hashes_match'])

        # Editing the note causes verify --current to detect drift
        note.write_text(note.read_text(encoding='utf-8') + '\n新改动\n', encoding='utf-8')
        v2 = ckpt.verify(ckpt_dir, current=True)
        self.assertFalse(v2['hashes_match'])
        self.assertTrue(any(f['kind'] == 'current_work_changed_or_missing' for f in v2['failures']))

    def test_render_pptx_text_extraction_and_embed_screenshots_overwrite(self):
        _, pack_dir, _, _, _, _ = make_fixture(self.root)
        pptx_path = self.root / 'deck.pptx'
        with zipfile.ZipFile(pptx_path, 'w') as zf:
            zf.writestr('ppt/slides/slide1.xml', (
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<p:cSld><p:spTree><p:sp><p:txBody>'
                '<a:p><a:r><a:t>第一页标题</a:t></a:r></a:p>'
                '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
            ))
            zf.writestr('ppt/slides/slide2.xml', (
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                '<p:cSld><p:spTree><p:sp><p:txBody>'
                '<a:p><a:r><a:t>第二页正文</a:t></a:r></a:p>'
                '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
            ))
        texts = rslides.extract_pptx_texts(pptx_path)
        self.assertEqual(texts, ['第一页标题', '第二页正文'])

        # Prepare mock rendered slide outputs matching pack_dir's 2 pages
        shots = self.root / 'shots'
        (shots / 'slides').mkdir(parents=True)
        (shots / 'slides' / 'slide_001.png').write_bytes(PNG_1X1)
        (shots / 'slides' / 'slide_002.png').write_bytes(PNG_1X1_ALT)
        rows = [
            {'page_idx': 0, 'slide_number': 1, 'path': 'slides/slide_001.png', 'width': 1, 'height': 1, 'text': texts[0]},
            {'page_idx': 1, 'slide_number': 2, 'path': 'slides/slide_002.png', 'width': 1, 'height': 1, 'text': texts[1]},
        ]
        rslides.write_outputs(pptx_path, shots, 'abc123', 120, 'MockRenderer', rows)

        preview_dir = self.root / 'preview'
        count = emb.embed(pack_dir, shots, preview_dir)
        self.assertEqual(count, 2)
        self.assertTrue((preview_dir / 'notes.md').is_file())
        with self.assertRaises(ValueError):
            emb.embed(pack_dir, shots, preview_dir, overwrite=False)
        self.assertEqual(emb.embed(pack_dir, shots, preview_dir, overwrite=True), 2)

    def test_aside_text_preserved_and_mergeable_with_prose(self):
        in_json = self.root / 'aside.json'
        in_json.write_text(json.dumps({
            'is_full_document': True,
            'pages': [{
                'page_idx': 0,
                'blocks': [
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.1 边注测试'},
                    {'type': 'text', 'content': '正文内容。'},
                    {'type': 'aside_text', 'content': '边注补充说明。'},
                ],
            }],
        }, ensure_ascii=False), encoding='utf-8')
        pack = self.root / 'aside_pack'
        ext.extract(in_json, pack)
        blocks = json.loads((pack / 'blocks.json').read_text(encoding='utf-8'))
        sec = self.root / 'aside_sec'
        prep.prepare(pack, sec, blocks[0]['block_id'], None)
        note = self.root / 'aside_note.md'
        note.write_text(
            f'<!-- block_id={blocks[0]["block_id"]} -->\n## 1.1 边注测试\n\n'
            f'<!-- block_id={blocks[1]["block_id"]} -->\n<!-- block_id={blocks[2]["block_id"]} -->\n'
            '正文内容与边注说明合并呈现。\n',
            encoding='utf-8',
        )
        rc, report = run_cov_cli(sec, note, strict=True)
        self.assertEqual(rc, 0)
        self.assertTrue(report['check_passed'])

    def test_nested_brackets_in_image_alt_and_merge_after_order_adjustment_and_text_override(self):
        in_json = self.root / 'ppt_edge.json'
        img_file = self.root / 'fig.png'
        img_file.write_bytes(PNG_1X1)
        in_json.write_text(json.dumps({
            'is_full_document': True,
            'pages': [{
                'page_idx': 0,
                'blocks': [
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.2 发展过程'},
                    {'type': 'text', 'content': '重复页眉文字'},
                    {'type': 'text', 'content': '手工'},
                    {'type': 'text', 'content': '中间列'},
                    {'type': 'text', 'content': '操作阶段'},
                    {'type': 'image', 'content': '', 'image_source': 'fig.png'},
                ],
            }],
        }, ensure_ascii=False), encoding='utf-8')
        pack = self.root / 'ppt_pack'
        ext.extract(in_json, pack)
        blocks = json.loads((pack / 'blocks.json').read_text(encoding='utf-8'))
        # Exclude repeated header misclassified as text via --overrides
        sec = self.root / 'ppt_sec'
        notes_dir = self.root / 'ppt_notes'
        notes_dir.mkdir()
        prep.prepare(pack, sec, blocks[0]['block_id'], None,
                     overrides={blocks[1]['block_id']: 'running_header'}, notes_dir=notes_dir)
        sec_data = json.loads((sec / 'sections.json').read_text(encoding='utf-8'))
        self.assertEqual([x['block_id'] for x in sec_data['excluded']], [blocks[1]['block_id']])

        res = {r['block_id']: r for r in json.loads((sec / 'resources.json').read_text(encoding='utf-8'))}
        img_path = res[blocks[5]['block_id']]['note_images'][0]['path']
        # Reorder blocks[2], blocks[4] adjacent via order_adjustments and merge them;
        # use nested square brackets inside image alt text.
        layout = self.root / 'layout.json'
        layout.write_text(json.dumps({
            'format': 'mineru4-layout-review/1',
            'source_id': sec_data['source_id'],
            'order_adjustments': [{
                'source_order': [blocks[2]['block_id'], blocks[3]['block_id'], blocks[4]['block_id']],
                'note_order': [blocks[2]['block_id'], blocks[4]['block_id'], blocks[3]['block_id']],
                'reason': '还原竖排文字顺序',
                'evidence': '对照原页左列与中列排版',
            }],
            'merged_blocks': [{
                'block_ids': [blocks[2]['block_id'], blocks[4]['block_id']],
                'reason': '合并重排后相邻的竖排文字',
                'evidence': '同属第一列手工操作阶段',
            }],
        }, ensure_ascii=False), encoding='utf-8')
        note = notes_dir / 'ch.md'
        note.write_text(
            f'<!-- block_id={blocks[0]["block_id"]} -->\n## 1.2 发展过程\n\n'
            f'<!-- block_id={blocks[2]["block_id"]} -->\n<!-- block_id={blocks[4]["block_id"]} -->\n手工操作阶段。\n\n'
            f'<!-- block_id={blocks[3]["block_id"]} -->\n中间列说明。\n\n'
            f'<!-- block_id={blocks[5]["block_id"]} -->\n'
            f'![演进图[多道批处理/分时]](<{img_path}>)\n',
            encoding='utf-8',
        )
        report = cov.check(sec, [note], strict=True, layout_review=layout)
        self.assertTrue(report['check_passed'], json.dumps(report, ensure_ascii=False))
        self.assertEqual(report['missing'], [])
        # Also verify package_notes handles nested brackets in alt text cleanly
        out_del = self.root / 'ppt_delivery'
        pkg_res = pkg.package([note], out_del, self.root / 'ppt_portable.json',
                              sections=sec, reader_copy=True)
        self.assertEqual(len(pkg_res['images']), 1)

    def test_decorative_and_noise_overrides_exclude_junk_icons_and_cover_metadata(self):
        in_json = self.root / 'clean_slide.json'
        (self.root / 'icon.png').write_bytes(PNG_1X1)
        (self.root / 'diagram.png').write_bytes(PNG_1X1_ALT)
        in_json.write_text(json.dumps({
            'is_full_document': True,
            'pages': [{
                'page_idx': 0,
                'blocks': [
                    {'type': 'doc_title', 'level': 1, 'content': '主讲人：示例教师'},
                    {'type': 'text', 'content': '正常使用填空题需3.0以上版本雨课堂'},
                    {'type': 'image', 'content': '', 'image_source': 'icon.png'},
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.1 操作系统目标'},
                    {'type': 'text', 'content': '操作系统提高资源利用率并方便用户使用。'},
                    {'type': 'image', 'content': '', 'image_source': 'diagram.png'},
                ],
            }],
        }, ensure_ascii=False), encoding='utf-8')
        pack = self.root / 'clean_pack'
        ext.extract(in_json, pack)
        blocks = json.loads((pack / 'blocks.json').read_text(encoding='utf-8'))
        overrides = {
            blocks[0]['block_id']: 'noise',
            blocks[1]['block_id']: 'noise',
            blocks[2]['block_id']: 'decorative',
        }
        sec = self.root / 'clean_sec'
        notes_dir = self.root / 'clean_notes'
        notes_dir.mkdir()
        # Conflicting resource_overrides on an excluded decorative block must fail
        with self.assertRaises(ValueError):
            prep.prepare(
                pack, sec, blocks[0]['block_id'], None,
                overrides=overrides,
                resource_overrides={blocks[2]['block_id']: {'type': 'chart', 'reason': 'x', 'evidence': 'y'}},
                notes_dir=notes_dir,
            )
        sec_data = prep.prepare(pack, sec, blocks[0]['block_id'], None, overrides=overrides, notes_dir=notes_dir)
        self.assertEqual(
            [(x['block_id'], x['reason']) for x in sec_data['excluded']],
            [(blocks[0]['block_id'], 'noise'), (blocks[1]['block_id'], 'noise'), (blocks[2]['block_id'], 'decorative')],
        )
        self.assertEqual([x['block_id'] for x in sec_data['expected']],
                         [blocks[3]['block_id'], blocks[4]['block_id'], blocks[5]['block_id']])
        resources = json.loads((sec / 'resources.json').read_text(encoding='utf-8'))
        self.assertEqual([r['block_id'] for r in resources], [blocks[5]['block_id']])

        img_md = resources[0]['note_images'][0]['markdown']
        note = notes_dir / 'ch1.md'
        note.write_text(
            f'<!-- block_id={blocks[3]["block_id"]} -->\n## 1.1 操作系统目标\n\n'
            f'<!-- block_id={blocks[4]["block_id"]} -->\n操作系统提高资源利用率并方便用户使用。\n\n'
            f'<!-- block_id={blocks[5]["block_id"]} -->\n{img_md}\n',
            encoding='utf-8',
        )
        report = cov.check(sec, [note], strict=True)
        self.assertTrue(report['check_passed'], json.dumps(report, ensure_ascii=False))
        self.assertEqual(report['missing'], [])

    def test_render_pdf_pages_parsing_and_validation(self):
        self.assertEqual(rpdf.parse_pages('6, 26, 10-12, 6'), [6, 26, 10, 11, 12])
        for bad in ('', '0', '5-2', 'abc', '1-2-3'):
            with self.assertRaises(ValueError):
                rpdf.parse_pages(bad)
        self.assertEqual(rpdf.parse_crop('0.05, 0.2, 0.95, 0.9'), (0.05, 0.2, 0.95, 0.9))
        self.assertIsNone(rpdf.parse_crop(None))
        for bad_crop in ('0.1,0.2,0.3', '0.5,0.2,0.4,0.9', '-0.1,0,1,1', '0,0,1.2,1'):
            with self.assertRaises(ValueError):
                rpdf.parse_crop(bad_crop)
        fake_pdf = self.root / 'sample.pdf'
        fake_pdf.write_bytes(b'%PDF-1.4\n')
        with self.assertRaises(ValueError):
            rpdf.render_pages(self.root / 'missing.pdf', '1', self.root / 'out')
        with self.assertRaises(ValueError):
            rpdf.render_pages(fake_pdf, '1', self.root / 'out', dpi=10)
        with self.assertRaises(ValueError):
            rpdf.render_pages(fake_pdf, '1', self.root, overwrite=True)

    def test_slide_covered_override_excludes_resource_blocks_but_rejects_prose(self):
        in_json = self.root / 'pptx_slide.json'
        (self.root / 'frag.png').write_bytes(PNG_1X1)
        in_json.write_text(json.dumps({
            'is_full_document': True,
            'pages': [{
                'page_idx': 0,
                'blocks': [
                    {'type': 'paragraph_title', 'level': 1, 'content': '1.4 Protocol 字段'},
                    {'type': 'text', 'content': 'Protocol字段标识封装的协议数据类型。'},
                    {'type': 'image', 'content': '', 'image_source': 'frag.png'},
                    {'type': 'table', 'content': '<table><tr><th>字段值</th><th>协议</th></tr><tr><td>0x0021</td><td>IP</td></tr></table>'},
                ],
            }],
        }, ensure_ascii=False), encoding='utf-8')
        pack = self.root / 'pptx_pack'
        ext.extract(in_json, pack)
        blocks = json.loads((pack / 'blocks.json').read_text(encoding='utf-8'))
        sec = self.root / 'pptx_sec'
        notes_dir = self.root / 'pptx_notes'
        notes_dir.mkdir()
        slide_png = self.root / 'slide_016.png'
        slide_png.write_bytes(PNG_1X1_ALT)

        # Prose blocks must NOT be excluded via slide_covered
        with self.assertRaises(ValueError):
            prep.prepare(pack, sec, blocks[0]['block_id'], None,
                         overrides={blocks[1]['block_id']: 'slide_covered'}, notes_dir=notes_dir)

        # Resource blocks (fragment image + raw HTML table already visible in full slide PNG) pass cleanly
        overrides = {
            blocks[2]['block_id']: 'slide_covered',
            blocks[3]['block_id']: 'slide_covered',
        }
        sec_data = prep.prepare(pack, sec, blocks[0]['block_id'], None, overrides=overrides, notes_dir=notes_dir)
        self.assertEqual(
            [(x['block_id'], x['reason']) for x in sec_data['excluded']],
            [(blocks[2]['block_id'], 'slide_covered'), (blocks[3]['block_id'], 'slide_covered')],
        )
        note = notes_dir / 'ch3.md'
        note.write_text(
            f'<!-- block_id={blocks[0]["block_id"]} -->\n#### Protocol 字段\n\n'
            f'<!-- block_id={blocks[1]["block_id"]} -->\n'
            'Protocol 字段用于多路复用，下图取值按十六进制号段划分。\n\n'
            '![Slide 16: Protocol字段与常见取值](../slide_016.png)\n',
            encoding='utf-8',
        )
        report = cov.check(sec, [note], strict=True)
        self.assertTrue(report['check_passed'], json.dumps(report, ensure_ascii=False))
        self.assertEqual(report['missing'], [])


if __name__ == '__main__':
    unittest.main()
