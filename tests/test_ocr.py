import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import cv2
import numpy as np
from visual_accessibility.ocr import estimate_colors, analyze_auto_screenshot
from visual_accessibility.analyzer import contrast_ratio

ROOT = Path(__file__).resolve().parents[1]

class OCRTests(unittest.TestCase):
    def test_uniform_background(self):
        img = np.full((60,100,3), 20, np.uint8)
        img[20:30,30:50] = 220
        fg,bg = estimate_colors(img,[25,15,35,20])
        self.assertGreater(contrast_ratio(fg,bg),4.5)

    def test_textured_background_rejected(self):
        rng = np.random.default_rng(1)
        img = rng.integers(0,256,(60,100,3),dtype=np.uint8)
        self.assertIsNone(estimate_colors(img,[25,15,35,20]))

    @patch('visual_accessibility.ocr.text_boxes')
    def test_findings(self, detect):
        detect.return_value = [
            {'text':'HEALTH 100','bbox':[68,83,173,23],'ocr_confidence':95},
            {'text':'QUEST OBJECTIVE','bbox':[66,173,228,22],'ocr_confidence':95},
            {'text':'SAMPLE GAME HUD','bbox':[67,232,145,11],'ocr_confidence':95}]
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'annotated.png'
            result = analyze_auto_screenshot(ROOT/'examples'/'sample_game_ui.png',out)
            self.assertEqual({(f['rule_id'],f['source']['region_id']) for f in result['findings']}, {(1,'ocr_2'),(2,'ocr_3')})
            self.assertTrue(out.exists())

    @patch('visual_accessibility.ocr.text_boxes',return_value=[])
    def test_no_text_is_unknown(self, detect):
        result = analyze_auto_screenshot(ROOT/'examples'/'sample_game_ui.png')
        self.assertTrue(result['warnings'])
        self.assertEqual(result['observations'],[])
