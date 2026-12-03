"""Render selected pages (or cropped regions) from a local PDF to PNG images."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
from urllib.parse import quote


def png_size(path: Path):
    header = path.read_bytes()[:24]
    if len(header) != 24 or header[:8] != b'\x89PNG\r\n\x1a\n':
        raise ValueError(f'Invalid PNG: {path}')
    return struct.unpack('>II', header[16:24])


def parse_pages(spec: str):
    """Parse 1-based page numbers and ranges like '6,26' or '1-3,10'."""
    if not spec or not spec.strip():
        raise ValueError('Provide at least one 1-based page number or range (e.g. 6,26 or 10-12)')
    pages = []
    seen = set()
    for token in spec.split(','):
        part = token.strip()
        if not part:
            continue
        if '-' in part:
            pieces = part.split('-')
            if len(pieces) != 2 or not pieces[0].strip().isdigit() or not pieces[1].strip().isdigit():
                raise ValueError(f'Invalid page range: {part}')
            start, stop = int(pieces[0].strip()), int(pieces[1].strip())
            if start < 1 or stop < start:
                raise ValueError(f'Invalid page range bounds: {part}')
            nums = range(start, stop + 1)
        else:
            if not part.isdigit():
                raise ValueError(f'Invalid page number: {part}')
            num = int(part)
            if num < 1:
                raise ValueError(f'Page numbers are 1-based: {part}')
            nums = [num]
        for num in nums:
            if num not in seen:
                seen.add(num)
                pages.append(num)
    if not pages:
        raise ValueError('No valid page numbers specified')
    return pages


def parse_crop(spec: str):
    """Parse normalized crop box 'x0,y0,x1,y1' with values in [0, 1]."""
    if not spec:
        return None
    parts = [p.strip() for p in spec.split(',')]
    if len(parts) != 4:
        raise ValueError('Crop box must have 4 comma-separated floats: x0,y0,x1,y1')
    try:
        x0, y0, x1, y1 = (float(p) for p in parts)
    except ValueError as exc:
        raise ValueError(f'Invalid crop coordinates: {spec}') from exc
    if not (0.0 <= x0 < x1 <= 1.0 and 0.0 <= y0 < y1 <= 1.0):
        raise ValueError('Crop coordinates must satisfy 0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1')
    return (x0, y0, x1, y1)


def apply_crop(path: Path, crop):
    if crop is None:
        return
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError('Cropping requires Pillow (PIL); omit --crop or install pillow') from exc
    with Image.open(path) as img:
        w, h = img.size
        box = (
            max(0, int(round(crop[0] * w))),
            max(0, int(round(crop[1] * h))),
            min(w, int(round(crop[2] * w))),
            min(h, int(round(crop[3] * h))),
        )
        if box[2] <= box[0] or box[3] <= box[1]:
            raise ValueError(f'Crop box produced empty region: {box}')
        img.crop(box).save(path)


def relative_link(target: Path, directory: Path):
    return quote(Path(os.path.relpath(target, directory)).as_posix(), safe='/:')


def render_with_pypdfium2(pdf_path: Path, pages, out_dir: Path, dpi: int):
    import pypdfium2 as pdfium
    doc = pdfium.PdfDocument(str(pdf_path))
    try:
        total = len(doc)
        for p in pages:
            if p > total:
                raise ValueError(f'Page {p} out of range (PDF has {total} pages)')
        rendered = []
        for p in pages:
            page = doc[p - 1]
            bitmap = page.render(scale=dpi / 72.0)
            dest = out_dir / f'page_{p:03d}.png'
            bitmap.to_pil().save(dest)
            rendered.append((p, dest))
        return 'pypdfium2', total, rendered
    finally:
        if hasattr(doc, 'close'):
            doc.close()


def render_with_pymupdf(pdf_path: Path, pages, out_dir: Path, dpi: int):
    import fitz
    doc = fitz.open(str(pdf_path))
    try:
        total = len(doc)
        for p in pages:
            if p > total:
                raise ValueError(f'Page {p} out of range (PDF has {total} pages)')
        rendered = []
        for p in pages:
            pix = doc[p - 1].get_pixmap(dpi=dpi)
            dest = out_dir / f'page_{p:03d}.png'
            pix.save(str(dest))
            rendered.append((p, dest))
        return 'PyMuPDF', total, rendered
    finally:
        doc.close()


def render_with_pdftoppm(pdf_path: Path, pages, out_dir: Path, dpi: int):
    pdftoppm = shutil.which('pdftoppm')
    if not pdftoppm:
        raise RuntimeError('pdftoppm not found in PATH')
    rendered = []
    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for p in pages:
            prefix = tmp_dir / f'p_{p}'
            subprocess.run(
                [pdftoppm, '-png', '-r', str(dpi), '-f', str(p), '-l', str(p), str(pdf_path), str(prefix)],
                check=True, capture_output=True, text=True,
            )
            matches = sorted(tmp_dir.glob(f'p_{p}-*.png'))
            if not matches:
                raise ValueError(f'Page {p} could not be rendered by pdftoppm')
            dest = out_dir / f'page_{p:03d}.png'
            shutil.move(str(matches[0]), str(dest))
            rendered.append((p, dest))
    return 'pdftoppm', None, rendered


def render_pages(pdf, pages_spec, out, dpi=150, crop_spec=None, notes_dir=None, backend='auto', overwrite=False):
    pdf_path, out_dir = Path(pdf).resolve(), Path(out).resolve()
    if not pdf_path.is_file():
        raise ValueError(f'PDF not found: {pdf_path}')
    if not 36 <= dpi <= 600:
        raise ValueError('DPI must be between 36 and 600')
    pages = parse_pages(pages_spec)
    crop = parse_crop(crop_spec)
    notes_root = Path(notes_dir).resolve() if notes_dir is not None else None
    if out_dir.exists() and any(out_dir.iterdir()):
        if not overwrite:
            raise ValueError('Output directory must be empty or nonexistent (or pass --overwrite)')
        if pdf_path == out_dir or pdf_path.is_relative_to(out_dir):
            raise ValueError('Refusing to overwrite a directory containing the source PDF')
        if notes_root is not None and (notes_root == out_dir or notes_root.is_relative_to(out_dir)):
            raise ValueError('Refusing to overwrite a directory containing the notes directory')
        shutil.rmtree(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    backends = {
        'pypdfium2': render_with_pypdfium2,
        'pymupdf': render_with_pymupdf,
        'pdftoppm': render_with_pdftoppm,
    }
    order = [backend] if backend in backends else ['pypdfium2', 'pymupdf', 'pdftoppm']
    renderer_name = total_pages = rendered = None
    errors = []
    for name in order:
        try:
            renderer_name, total_pages, rendered = backends[name](pdf_path, pages, out_dir, dpi)
            break
        except (ImportError, RuntimeError) as exc:
            errors.append(f'{name}: {exc}')
    if rendered is None:
        raise RuntimeError('No PDF renderer available (' + '; '.join(errors) + '); install pypdfium2, PyMuPDF, or pdftoppm')

    rows = []
    for p, dest in rendered:
        apply_crop(dest, crop)
        width, height = png_size(dest)
        row = {
            'page_number': p,
            'page_idx': p - 1,
            'path': dest.relative_to(out_dir).as_posix(),
            'width': width,
            'height': height,
        }
        if crop is not None:
            row['crop'] = list(crop)
        if notes_root is not None:
            link = relative_link(dest, notes_root)
            row['note_image'] = {'path': link, 'markdown': f'![第 {p} 页图示](<{link}>)'}
        rows.append(row)

    manifest = {
        'format': 'mineru4-pdf-pages/1',
        'source': str(pdf_path),
        'source_sha256': hashlib.sha256(pdf_path.read_bytes()).hexdigest(),
        'dpi': dpi,
        'renderer': renderer_name,
        'total_pages': total_pages,
        'count': len(rows),
        'pages': rows,
    }
    (out_dir / 'pages.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--pdf', required=True, help='Source PDF path')
    parser.add_argument('--pages', required=True, help='1-based page list or ranges, e.g. 6,26 or 10-12')
    parser.add_argument('--out', required=True, help='Output directory for PNGs and pages.json')
    parser.add_argument('--dpi', type=int, default=150, help='Render DPI (36-600, default 150)')
    parser.add_argument('--crop', help='Optional normalized crop box x0,y0,x1,y1 in [0,1] (requires Pillow)')
    parser.add_argument('--notes-dir', help='Final Markdown directory; add ready-to-copy relative links to pages.json')
    parser.add_argument('--backend', choices=('auto', 'pypdfium2', 'pymupdf', 'pdftoppm'), default='auto')
    parser.add_argument('--overwrite', action='store_true', help='Replace an existing output directory')
    args = parser.parse_args()
    result = render_pages(
        args.pdf, args.pages, args.out, dpi=args.dpi, crop_spec=args.crop,
        notes_dir=args.notes_dir, backend=args.backend, overwrite=args.overwrite,
    )
    print(json.dumps({'count': result['count'], 'dpi': result['dpi'], 'renderer': result['renderer'],
                      'pages': [r['page_number'] for r in result['pages']]}, ensure_ascii=True))


if __name__ == '__main__':
    main()
