import tempfile
import unittest
from pathlib import Path
import cv2
import numpy as np
from visual_accessibility import VisualAnalyzer


class LocalFlashingTests(unittest.TestCase):
    def evaluate(self, values, fps=20, **kwargs):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'test.avi'
            writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*'MJPG'), fps, (160, 96))
            if not writer.isOpened():
                self.skipTest('MJPG unavailable')
            try:
                for value in values:
                    frame = np.full((96, 160, 3), 20, dtype=np.uint8)
                    frame[:24, :40] = value
                    writer.write(frame)
            finally:
                writer.release()
            return VisualAnalyzer().detect_flashing(path, **kwargs)

    def test_local_reversals(self):
        result = self.evaluate([20, 230] * 20)
        self.assertTrue(result['rule_triggered'])
        self.assertEqual(result['global_max_transitions_in_one_second'], 0)
        self.assertEqual(result['peak_region']['type'], 'tile')
        self.assertEqual(result['peak_region']['normalized_bbox'], [0, 0, .25, .25])

    def test_single_change(self):
        self.assertFalse(self.evaluate([20]*10 + [230]*30)['rule_triggered'])

    def test_constant_tile(self):
        self.assertEqual(self.evaluate([230]*40)['max_transitions_in_one_second'], 0)

    def test_slow_reversals(self):
        self.assertFalse(self.evaluate(([20]*20 + [230]*20)*2)['rule_triggered'])

    def test_low_fps_warning(self):
        result = self.evaluate([20]*10, fps=5)
        self.assertTrue(result['warnings'])
        self.assertTrue(result['review_required'])

    def test_duration_limit(self):
        result = self.evaluate([20]*40, max_seconds=.5)
        self.assertTrue(result['truncated'])
        self.assertEqual(result['seconds_analyzed'], .5)
