"""Backend adapter for saved, validated local uploads; no Flask dependency."""
from __future__ import annotations

from pathlib import Path
import logging
from typing import Iterable, Any
from uuid import uuid4

import cv2

from .pipeline import analyze_config

_IMAGE_EXTENSIONS = {'.png', '.jpg', '.jpeg', '.webp'}
_VIDEO_EXTENSIONS = {'.mp4', '.avi', '.mov', '.webm'}


def analyze_media(*, image_paths: Iterable[str | Path] = (),
                  video_paths: Iterable[str | Path] = (),
                  output_dir: str | Path) -> dict[str, Any]:
    """Return JSON-ready visual evidence. Call only with server-owned paths.

    Each request receives its own artifact directory. Errors are isolated per
    upload. No detected issue is not a global pass. The caller owns upload
    validation, resource limits, access control, and artifact cleanup.
    """
    root = Path(output_dir).resolve() / uuid4().hex
    root.mkdir(parents=True, exist_ok=False)
    result = {'module': 'visual_analysis', 'schema_version': '0.1',
              'images': [], 'videos': [], 'facts': [], 'findings': [],
              'warnings': [], 'errors': []}
    for kind, paths, allowed in (('images', image_paths, _IMAGE_EXTENSIONS),
                                 ('videos', video_paths, _VIDEO_EXTENSIONS)):
        for index, raw_path in enumerate(paths, 1):
            path = Path(raw_path).resolve()
            source = {'media_type': kind[:-1], 'filename': path.name,
                      'media_id': f'{kind}_{index}'}
            try:
                if path.suffix.lower() not in allowed:
                    raise ValueError('Unsupported file extension')
                if not path.is_file():
                    raise FileNotFoundError('Upload is missing')
                item = {'path': str(path)}
                if kind == 'images':
                    item['auto_text'] = True
                partial = analyze_config({kind: [item]}, root / source['media_id'], root)
            except (ValueError, OSError, RuntimeError, cv2.error):
                # Do not expose internal paths or exception details to clients.
                logging.getLogger(__name__).exception("Visual media analysis failed for %s", source["media_id"])
                result['errors'].append({**source, 'message': 'Media could not be analyzed; check the file format and server logs.'})
                continue
            for key in ('facts', 'findings'):
                for record in partial[key]:
                    record['source']['media_id'] = source['media_id']
            result['warnings'].extend(f"{path.name}: {warning}" for warning in partial['warnings'])
            for key in ('images', 'videos', 'facts', 'findings'):
                result[key].extend(partial[key])
    result['rule_summary'] = []
    for rule_id in (1, 2, 4, 8, 10):
        observations = [f for f in result['facts'] if f.get('rule_id') == rule_id]
        flagged = sum(f.get('rule_triggered') is True for f in observations)
        result['rule_summary'].append({'rule_id': rule_id, 'observations': len(observations),
            'flagged_observations': flagged,
            'status': 'potential_issue' if flagged else ('no_issue_detected' if observations else 'not_assessed')})
    return result
