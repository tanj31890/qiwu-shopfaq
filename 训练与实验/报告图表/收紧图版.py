"""Join the vector artwork across verified blank gutters without scaling it."""
from pathlib import Path

import numpy as np
import pymupdf


# Fractions locate the intended gutters on the full-size plates. Only the
# measured blank portion is removed, and a physical gap remains at each join.
VERTICAL = {
    '01': ((.196, 5.0),),
    '03': ((.075, 5.8), (.474, 4.5), (.533, 4.5), (.580, 4.7), (.647, 4.7)),
    '04': ((.072, 5.5), (.401, 4.7), (.536, 4.0), (.615, 4.0), (.694, 4.0), (.773, 4.0)),
    '07': ((.063, 4.4), (.466, 4.5), (.502, 4.5), (.563, 4.5),
           (.621, 4.5), (.831, 4.3), (.892, 5.0)),
}
HORIZONTAL = {'02': ((.167, 6.5), (.757, 5.4)), '05': ((.546, 6.5),)}
RASTER_SCALE = 5
MARGIN = 3.1


def retained_intervals(occupied, size, gutters):
    first, last = np.flatnonzero(occupied)[[0, -1]]
    to_points = size / len(occupied)
    start = max(0, first * to_points - MARGIN)
    end = min(size, (last + 1) * to_points + MARGIN)
    spans = []
    for fraction, remaining in gutters:
        middle = round(fraction * len(occupied))
        if not first < middle < last or occupied[middle]:
            continue
        left = np.flatnonzero(occupied[:middle])[-1] + 1
        right = np.flatnonzero(occupied[middle:])[0] + middle
        blank_left, blank_right = left * to_points, right * to_points
        cut_start = blank_left + remaining / 2
        cut_end = blank_right - remaining / 2
        if cut_end > cut_start:
            spans.append((start, cut_start))
            start = cut_end
    return spans + [(start, end)]


def compact_plate(path: Path):
    with pymupdf.open(path) as original:
        page = original[0]
        width, height = page.rect.width, page.rect.height
        preview = page.get_pixmap(matrix=pymupdf.Matrix(RASTER_SCALE, RASTER_SCALE),
                                  colorspace=pymupdf.csGRAY)
        ink = np.frombuffer(preview.samples, dtype=np.uint8).reshape(
            preview.height, preview.width) < 255
        number = path.name[:2]
        columns = retained_intervals(ink.any(axis=0), width, HORIZONTAL.get(number, ()))
        rows = retained_intervals(ink.any(axis=1), height, VERTICAL.get(number, ()))
        out_width = sum(right - left for left, right in columns)
        out_height = sum(bottom - top for top, bottom in rows)
        with pymupdf.open() as arranged:
            result = arranged.new_page(width=out_width, height=out_height)
            y = 0
            for top, bottom in rows:
                x = 0
                for left, right in columns:
                    # Match source and destination dimensions in PDF points.
                    target = pymupdf.Rect(x, y, x + right - left, y + bottom - top)
                    result.show_pdf_page(target, original, 0,
                                         clip=pymupdf.Rect(left, top, right, bottom))
                    x += right - left
                y += bottom - top
            pdf = arranged.tobytes(garbage=4, deflate=True)
            dpi = 450 if number == '01' else 400
            png = result.get_pixmap(dpi=dpi).tobytes('png')
    path.write_bytes(pdf)
    path.with_suffix('.png').write_bytes(png)
    print(f'{path.stem}: {width:.1f} × {height:.1f} → {out_width:.1f} × {out_height:.1f} pt')


def compact_plates(directory: Path):
    for path in sorted(directory.glob('[0-9][0-9]-*.pdf')):
        compact_plate(path)
