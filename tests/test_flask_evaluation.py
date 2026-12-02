import io
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np

from app import MIB, app


class FlaskEvaluationTests(unittest.TestCase):
    def setUp(self):
        self.client = app.test_client()

    def evaluate(self, **fields):
        return self.client.post(
            '/evaluate', data={'game_name': ' Demo ', **fields},
            content_type='multipart/form-data',
        )

    def test_questionnaire_only_submission(self):
        response = self.evaluate(missing_subtitles='yes', image=(io.BytesIO(), ''))
        self.assertEqual(200, response.status_code)
        result = response.get_json()
        self.assertEqual('Demo', result['game_name'])
        self.assertEqual(['R3'], [finding['rule_id'] for finding in result['findings']])
        self.assertEqual(1, result['rules_assessed'])
        self.assertEqual(9, len(result['unknown_rules']))

    def test_screenshot_findings_reach_dashboard(self):
        encoded, image = cv2.imencode('.png', np.zeros((80, 120, 3), np.uint8))
        self.assertTrue(encoded)
        boxes = [{'text': 'HP', 'bbox': [20, 20, 20, 10], 'ocr_confidence': 95.0}]
        with patch('visual_accessibility.ocr.text_boxes', return_value=boxes):
            response = self.evaluate(image=(io.BytesIO(image.tobytes()), '../../hud.png'))
        self.assertEqual(200, response.status_code)
        result = response.get_json()
        finding = next(f for f in result['findings'] if f['rule_id'] == 'R2')
        self.assertTrue(finding['review_required'])
        self.assertIn('hud.png', finding['evidence_details'][0]['where'])
        self.assertTrue(result['media_evidence'])
        self.assertNotIn('game-accessibility-', response.get_data(as_text=True))

    def test_valid_video_is_assessed_when_screenshot_fails(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'clip.avi'
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), 20, (64, 64))
            self.assertTrue(writer.isOpened())
            try:
                for _ in range(24):
                    writer.write(np.zeros((64, 64, 3), np.uint8))
            finally:
                writer.release()
            video = path.read_bytes()

        with self.assertLogs('visual_accessibility.integration', level='ERROR'):
            response = self.evaluate(
                image=(io.BytesIO(b'corrupt'), 'broken.png'),
                video=(io.BytesIO(video), 'clip.avi'),
            )
        self.assertEqual(200, response.status_code)
        result = response.get_json()
        statuses = {rule['rule_id']: rule['status'] for rule in result['rule_status']}
        self.assertEqual('no_issue_detected', statuses['R4'])
        self.assertEqual('not_assessed', statuses['R2'])
        self.assertTrue(any('broken.png' in message for message in result['warnings']))
        self.assertNotIn('game-accessibility-', response.get_data(as_text=True))

    def test_rejected_uploads_return_json(self):
        cases = [
            ('wrong extension', 'image', b'data', 'clip.wav', 400, 'Unsupported file type'),
            ('empty file', 'image', b'', 'hud.png', 400, 'empty'),
            ('oversize file', 'text_file', b'x' * (2 * MIB + 1), 'notes.txt', 413, 'exceeds'),
        ]
        for name, field, contents, filename, status, message in cases:
            with self.subTest(name=name):
                response = self.evaluate(**{field: (io.BytesIO(contents), filename)})
                self.assertEqual(status, response.status_code)
                self.assertIn(message, response.get_json()['error'])
