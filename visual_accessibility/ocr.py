"""Optional OCR-assisted text screening. Tesseract must be installed separately."""
from __future__ import annotations

import csv
import io
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

import cv2
import numpy as np

from .analyzer import _read_image, _write_image, contrast_ratio


def text_boxes(image: np.ndarray, min_confidence: float = 50) -> list[dict]:
    executable = os.environ.get('TESSERACT_CMD') or shutil.which('tesseract')
    if not executable:
        raise RuntimeError('Tesseract not found; install it or set TESSERACT_CMD.')
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / 'input.png'
        _write_image(path, image)
        try:
            result = subprocess.run([executable, str(path), 'stdout', '--psm', '11', 'tsv'],
                                    capture_output=True, text=True, encoding='utf-8',
                                    errors='replace', timeout=60, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            raise RuntimeError(f'OCR failed: {exc}') from exc
    groups = {}
    for row in csv.DictReader(io.StringIO(result.stdout), delimiter='\t', quoting=csv.QUOTE_NONE):
        if row['level'] != '5' or not row['text'].strip() or float(row['conf']) < min_confidence:
            continue
        key = tuple(row[k] for k in ('page_num', 'block_num', 'par_num', 'line_num'))
        groups.setdefault(key, []).append(row)
    boxes = []
    for words in groups.values():
        x = min(int(w['left']) for w in words)
        y = min(int(w['top']) for w in words)
        right = max(int(w['left']) + int(w['width']) for w in words)
        bottom = max(int(w['top']) + int(w['height']) for w in words)
        boxes.append({'text': ' '.join(w['text'] for w in words),
                      'bbox': [x, y, right-x, bottom-y],
                      'ocr_confidence': round(min(float(w['conf']) for w in words), 2)})
    return boxes


def estimate_colors(image: np.ndarray, bbox: list[int]) -> tuple[list[int], list[int]] | None:
    """Estimate colors only when the surrounding border is fairly uniform."""
    x, y, w, h = bbox
    H, W = image.shape[:2]
    if min(x, y) < 0 or w < 1 or h < 1 or x+w > W or y+h > H:
        return None
    pad = max(2, round(h * 0.2))
    x0, y0 = max(0, x-pad), max(0, y-pad)
    x1, y1 = min(W, x+w+pad), min(H, y+h+pad)
    outer = image[y0:y1, x0:x1]
    mask = np.ones(outer.shape[:2], dtype=bool)
    mask[y-y0:y-y0+h, x-x0:x-x0+w] = False
    ring = outer[mask].astype(float)
    if not len(ring):
        return None
    background = np.median(ring, axis=0)
    if np.quantile(np.linalg.norm(ring-background, axis=1), .8) > 30:
        return None
    pixels = image[y:y+h, x:x+w].reshape(-1, 3).astype(float)
    distances = np.linalg.norm(pixels-background, axis=1)
    # The most distinct pixels approximate solid glyph interiors rather than antialiasing.
    threshold = max(12.0, float(np.quantile(distances, .85)))
    candidates = pixels[distances >= threshold]
    if len(candidates) < 3:
        return None
    foreground = np.median(candidates, axis=0)
    return (np.rint(foreground[::-1]).astype(int).tolist(),
            np.rint(background[::-1]).astype(int).tolist())


def analyze_auto_screenshot(path: str | Path, annotated_output: str | Path | None = None,
                            min_text_height: int = 16) -> dict:
    """Produce provisional R1/R2 findings; OCR misses are not accessibility passes."""
    if min_text_height < 1:
        raise ValueError('min_text_height must be positive')
    path = Path(path)
    image = _read_image(path)
    overlay = image.copy()
    observations, findings, warnings = [], [], []
    boxes = text_boxes(image)
    if not boxes:
        warnings.append('No text recognized; contrast and readability remain unassessed.')
    for index, box in enumerate(boxes, 1):
        x, y, w, h = box['bbox']
        source = {'image': path.name, 'region_id': f'ocr_{index}'}
        evidence = {**box, 'assessment': 'automated estimate; human review required'}
        colors = estimate_colors(image, box['bbox'])
        triggered = False
        checks = []
        if colors is not None:
            fg, bg = colors
            ratio = contrast_ratio(fg, bg)
            checks.append((1, 'ui_text_contrast', ratio < 4.5, {**evidence, 'text_rgb': fg,
                           'background_rgb': bg, 'contrast_ratio': round(ratio, 3), 'required_ratio': 4.5},
                           'visual_text_contrast', 'Verify text contrast and increase it if needed.'))
        else:
            warnings.append(f"{source['region_id']}: contrast could not be estimated reliably.")
        checks.append((2, 'text_height_pixels', h < min_text_height,
                       {**evidence, 'text_height_pixels': h, 'screening_height_pixels': min_text_height},
                       'visual_text_readability', 'Review text size at intended display scale; consider adjustable text scaling.'))
        for rule, feature, flag, details, category, recommendation in checks:
            observations.append({'rule_id': rule, 'feature': feature, 'source': source,
                                 'rule_triggered': flag, 'evidence': details})
            if flag:
                triggered = True
                findings.append({'rule_id': rule, 'category': category, 'severity': 'medium',
                                 'review_required': True, 'source': source,
                                 'recommendation': recommendation, 'evidence': details})
        color = (0, 0, 255) if triggered else (0, 180, 220)
        cv2.rectangle(overlay, (x, y), (x+w, y+h), color, 2)
        cv2.putText(overlay, source['region_id'], (x, max(12, y-4)), cv2.FONT_HERSHEY_SIMPLEX, .4, color, 1)
    if annotated_output is not None:
        _write_image(annotated_output, overlay)
    return {'image': str(path), 'width': int(image.shape[1]), 'height': int(image.shape[0]),
            'observations': observations, 'findings': findings, 'warnings': warnings,
            'annotated_image': str(annotated_output) if annotated_output else None}
