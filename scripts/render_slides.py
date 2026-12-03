"""Render a local PowerPoint deck to PNG and a source-linked embedding preview."""
import argparse
import hashlib
import html
import json
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ET
import zipfile


def png_size(path):
    header = path.read_bytes()[:24]
    if len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'Invalid PNG: {path}')
    return struct.unpack('>II', header[16:24])


def extract_pptx_texts(source: Path):
    """Extract per-slide plain text directly from PPTX XML using Python stdlib."""
    texts = []
    with zipfile.ZipFile(source) as zf:
        slide_names = [n for n in zf.namelist() if re.fullmatch(r'ppt/slides/slide(\d+)\.xml', n)]
        slide_names.sort(key=lambda n: int(re.search(r'(\d+)\.xml$', n).group(1)))
        for name in slide_names:
            root = ET.fromstring(zf.read(name))
            paragraphs = []
            for p in root.iter():
                if p.tag.endswith('}p'):
                    runs = [t.text for t in p.iter() if t.tag.endswith('}t') and t.text]
                    if runs:
                        paragraphs.append(''.join(runs))
            texts.append('\n'.join(paragraphs))
    return texts


def write_outputs(source, output, fingerprint, dpi, renderer_name, rows):
    manifest = dict(source=str(source), source_sha256=fingerprint, dpi=dpi,
                    renderer=renderer_name, count=len(rows), slides=rows)
    (output / 'slides.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    markdown, sections = [], []
    for row in rows:
        number, path, text = row['slide_number'], row['path'], row['text']
        markdown.append(f'## 第 {number} 页\n\n{text}\n\n![第 {number} 页]({path})')
        sections.append(f'<section><h2>第 {number} 页</h2><p>{html.escape(text)}</p><img src="{path}" alt="第 {number} 页"></section>')
    (output / 'embedded-notes.md').write_text('\n\n'.join(markdown), encoding='utf-8')
    (output / 'embedded-notes.html').write_text(
        '<!doctype html><html lang="zh"><meta charset="utf-8"><title>幻灯片截图预览</title>'
        '<style>body{max-width:1100px;margin:30px auto;font:16px sans-serif}section{margin-bottom:60px}p{white-space:pre-wrap}img{max-width:100%;border:1px solid #ddd}</style>'
        + ''.join(sections) + '</html>', encoding='utf-8')
    return manifest


def render_with_powerpoint(source: Path, output: Path, dpi: int):
    import pythoncom
    import win32com.client
    pythoncom.CoInitialize()
    app = presentation = None
    try:
        # Isolated automation instance; never close the user's existing presentation.
        app = win32com.client.DispatchEx('PowerPoint.Application')
        presentation = app.Presentations.Open(str(source), ReadOnly=True, WithWindow=False)
        total = presentation.Slides.Count
        if total < 1:
            raise ValueError('Presentation contains no slides')
        width = int(presentation.PageSetup.SlideWidth * dpi / 72)
        height = int(presentation.PageSetup.SlideHeight * dpi / 72)
        (output / 'slides').mkdir(parents=True, exist_ok=True)
        rows = []
        for index in range(1, total + 1):
            slide = presentation.Slides(index)
            path = output / 'slides' / f'slide_{index:03d}.png'
            for attempt in range(2):
                try:
                    slide.Export(str(path), 'PNG', width, height)
                    actual = png_size(path)
                    if actual != (width, height):
                        raise ValueError(f'Unexpected PNG dimensions: {actual}')
                    break
                except Exception:
                    if attempt:
                        raise
                    pythoncom.PumpWaitingMessages()
                    time.sleep(0.3)
            texts = []
            for shape in slide.Shapes:
                if shape.HasTextFrame and shape.TextFrame.HasText:
                    texts.append(shape.TextFrame.TextRange.Text.replace('\r', '\n'))
            rows.append(dict(page_idx=index - 1, slide_number=index, path=path.relative_to(output).as_posix(),
                             width=width, height=height, text='\n'.join(texts)))
            pythoncom.PumpWaitingMessages()
        return 'Microsoft PowerPoint COM', rows
    finally:
        try:
            if presentation is not None:
                presentation.Close()
        finally:
            try:
                if app is not None:
                    app.Quit()
            finally:
                pythoncom.CoUninitialize()


def render_pdf_to_pngs(pdf_path: Path, slides_dir: Path, dpi: int):
    slides_dir.mkdir(parents=True, exist_ok=True)
    # 1. Try pypdfium2
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(str(pdf_path))
        paths = []
        for idx in range(len(doc)):
            page = doc[idx]
            bitmap = page.render(scale=dpi / 72.0)
            out = slides_dir / f'slide_{idx + 1:03d}.png'
            bitmap.to_pil().save(out)
            paths.append(out)
        return paths, 'pypdfium2'
    except ImportError:
        pass
    # 2. Try PyMuPDF (fitz)
    try:
        import fitz
        doc = fitz.open(str(pdf_path))
        paths = []
        for idx, page in enumerate(doc):
            pix = page.get_pixmap(dpi=dpi)
            out = slides_dir / f'slide_{idx + 1:03d}.png'
            pix.save(str(out))
            paths.append(out)
        doc.close()
        return paths, 'PyMuPDF'
    except ImportError:
        pass
    # 3. Try pdftoppm
    pdftoppm = shutil.which('pdftoppm')
    if pdftoppm:
        prefix = slides_dir / 'raw'
        subprocess.run([pdftoppm, '-png', '-r', str(dpi), str(pdf_path), str(prefix)], check=True)
        generated = sorted(slides_dir.glob('raw-*.png'),
                           key=lambda p: int(re.search(r'(\d+)\.png$', p.name).group(1)))
        paths = []
        for idx, src_png in enumerate(generated, 1):
            dst = slides_dir / f'slide_{idx:03d}.png'
            src_png.rename(dst)
            paths.append(dst)
        return paths, 'pdftoppm'
    raise RuntimeError('LibreOffice converted to PDF, but no PDF-to-PNG renderer found (install pypdfium2, PyMuPDF, or pdftoppm)')


def render_with_libreoffice(source: Path, output: Path, dpi: int):
    soffice = shutil.which('soffice') or shutil.which('libreoffice')
    if not soffice:
        raise RuntimeError('LibreOffice (soffice) not found in PATH')
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        subprocess.run([soffice, '--headless', '--convert-to', 'pdf', '--outdir', str(tmp_dir), str(source)],
                       check=True, capture_output=True, text=True)
        pdfs = list(tmp_dir.glob('*.pdf'))
        if not pdfs:
            raise RuntimeError('LibreOffice did not produce a PDF file')
        png_paths, pdf_renderer = render_pdf_to_pngs(pdfs[0], output / 'slides', dpi)
    texts = extract_pptx_texts(source) if source.suffix.lower() == '.pptx' else []
    rows = []
    for index, path in enumerate(png_paths, 1):
        width, height = png_size(path)
        text = texts[index - 1] if index - 1 < len(texts) else ''
        rows.append(dict(page_idx=index - 1, slide_number=index, path=path.relative_to(output).as_posix(),
                         width=width, height=height, text=text))
    return f'LibreOffice + {pdf_renderer}', rows


def select_backend(requested: str):
    if requested in ('powerpoint', 'libreoffice'):
        return requested
    if sys.platform == 'win32':
        try:
            import pythoncom  # noqa: F401
            import win32com.client  # noqa: F401
            return 'powerpoint'
        except ImportError:
            pass
    if shutil.which('soffice') or shutil.which('libreoffice'):
        return 'libreoffice'
    raise RuntimeError('No slide rendering backend available; need Windows PowerPoint + pywin32 or LibreOffice (soffice)')


def run(source, output, dpi=120, backend='auto', overwrite=False):
    source, output = Path(source).resolve(), Path(output).resolve()
    if not 36 <= dpi <= 600:
        raise ValueError('DPI must be between 36 and 600')
    if output.exists() and any(output.iterdir()):
        if not overwrite:
            raise ValueError('Use an empty output directory (or pass --overwrite); screenshots are not reused')
        if source == output or source.is_relative_to(output):
            raise ValueError('Refusing to overwrite a directory containing the source presentation')
        shutil.rmtree(output)
    fingerprint = hashlib.sha256(source.read_bytes()).hexdigest()
    chosen = select_backend(backend)
    if chosen == 'powerpoint':
        renderer_name, rows = render_with_powerpoint(source, output, dpi)
    else:
        renderer_name, rows = render_with_libreoffice(source, output, dpi)
    return write_outputs(source, output, fingerprint, dpi, renderer_name, rows)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--src', required=True)
    parser.add_argument('--out', required=True)
    parser.add_argument('--dpi', type=int, default=120)
    parser.add_argument('--backend', choices=('auto', 'powerpoint', 'libreoffice'), default='auto')
    parser.add_argument('--overwrite', action='store_true', help='Replace an existing output directory')
    args = parser.parse_args()
    result = run(args.src, args.out, args.dpi, backend=args.backend, overwrite=args.overwrite)
    print(json.dumps(dict(count=result['count'], dpi=result['dpi'], renderer=result['renderer']), ensure_ascii=True))


if __name__ == '__main__':
    main()
