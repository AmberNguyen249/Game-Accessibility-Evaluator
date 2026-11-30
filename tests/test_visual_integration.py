import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from visual_accessibility.integration import analyze_media


class BackendIntegrationTests(unittest.TestCase):
    def test_empty_input_is_not_assessed(self):
        with tempfile.TemporaryDirectory() as tmp:
            result = analyze_media(output_dir=tmp)
            self.assertEqual([], result['findings'])
            self.assertTrue(all(r['status'] == 'not_assessed' for r in result['rule_summary']))
            json.dumps(result, allow_nan=False)

    def test_ocr_evidence_and_bad_upload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root / 'hud.png'
            cv2.imwrite(str(image), np.zeros((80, 120, 3), np.uint8))
            boxes = [{'text': 'HP', 'bbox': [20, 20, 20, 10], 'ocr_confidence': 95.0}]
            with patch('visual_accessibility.ocr.text_boxes', return_value=boxes):
                with self.assertLogs('visual_accessibility.integration', level='ERROR'):
                    result = analyze_media(image_paths=[root/'bad.png', image], output_dir=root/'out')
            self.assertEqual(1, len(result['images']))
            self.assertEqual(1, len(result['errors']))
            self.assertEqual(1, len(result['findings']))
            self.assertEqual('images_2', result['findings'][0]['source']['media_id'])
            self.assertEqual('potential_issue', result['rule_summary'][1]['status'])
            self.assertEqual('not_assessed', result['rule_summary'][0]['status'])
            json.dumps(result, allow_nan=False)

    def test_no_ocr_is_not_pass(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            image = root/'hud.png'
            cv2.imwrite(str(image), np.zeros((80,120,3), np.uint8))
            with patch('visual_accessibility.ocr.text_boxes', side_effect=RuntimeError('OCR unavailable')):
                result = analyze_media(image_paths=[image], output_dir=root/'out')
            self.assertTrue(result['warnings'])
            self.assertEqual('not_assessed', result['rule_summary'][0]['status'])
            self.assertEqual('not_assessed', result['rule_summary'][1]['status'])

    def test_request_artifacts_are_isolated(self):
        with tempfile.TemporaryDirectory() as tmp:
            analyze_media(output_dir=tmp)
            analyze_media(output_dir=tmp)
            self.assertEqual(2, len(list(Path(tmp).iterdir())))

    def test_video_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root/'constant.avi'
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*'MJPG'), 20, (64, 64))
            self.assertTrue(writer.isOpened())
            try:
                for _ in range(24):
                    writer.write(np.zeros((64, 64, 3), np.uint8))
            finally:
                writer.release()
            result = analyze_media(video_paths=[video], output_dir=root/'out')
            self.assertEqual([], result['errors'])
            self.assertEqual(1, len(result['videos']))
            self.assertEqual(4, result['facts'][0]['rule_id'])
            self.assertEqual('no_issue_detected', result['rule_summary'][2]['status'])
            json.dumps(result, allow_nan=False)
