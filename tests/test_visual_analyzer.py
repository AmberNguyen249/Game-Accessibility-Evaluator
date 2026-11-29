from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from visual_accessibility import VisualAnalyzer, contrast_ratio, relative_luminance
from visual_accessibility.__main__ import run_config


ROOT = Path(__file__).resolve().parents[1]


class ContrastTests(unittest.TestCase):
    def test_black_white_wcag_ratio(self):
        self.assertAlmostEqual(contrast_ratio([255, 255, 255], [0, 0, 0]), 21.0, places=5)

    def test_identical_colors_ratio(self):
        self.assertAlmostEqual(contrast_ratio([100, 120, 140], [100, 120, 140]), 1.0)

    def test_symmetry(self):
        self.assertAlmostEqual(contrast_ratio([255, 255, 0], [60, 70, 80]),
                               contrast_ratio([60, 70, 80], [255, 255, 0]))

    def test_relative_luminance(self):
        self.assertAlmostEqual(relative_luminance([0, 0, 0]), 0.0)
        self.assertAlmostEqual(relative_luminance([255, 255, 255]), 1.0)

    def test_bad_color(self):
        with self.assertRaises(ValueError):
            contrast_ratio([300, 0, 0], [0, 0, 0])


class ScreenshotTests(unittest.TestCase):
    def setUp(self):
        self.analyzer = VisualAnalyzer()
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        self.path = ROOT / "examples" / "sample_game_ui.png"
        self.regions = json.loads((ROOT / "examples" / "demo_config.json").read_text())["images"][0]["text_regions"]

    def tearDown(self):
        self.tmp.cleanup()

    def test_detect_low_contrast_and_pass_high(self):
        analyzed = self.analyzer.analyze_screenshot(self.path, self.regions,
                                                    self.directory / "annotated.png")
        self.assertEqual(len(analyzed["observations"]), 2)
        self.assertEqual(len(analyzed["findings"]), 1)
        self.assertFalse(analyzed["observations"][0]["rule_triggered"])
        self.assertTrue(analyzed["observations"][1]["rule_triggered"])
        self.assertLess(analyzed["observations"][1]["evidence"]["contrast_ratio"], 4.5)
        self.assertTrue((self.directory / "annotated.png").exists())

    def test_manual_readability_and_label_review(self):
        region = dict(self.regions[0], readable_at_intended_size=False, has_clear_label=False)
        analyzed = self.analyzer.analyze_screenshot(self.path, [region])
        self.assertEqual({f["rule_id"] for f in analyzed["findings"]}, {2, 8})
        self.assertEqual({f["rule_id"] for f in analyzed["observations"]}, {1, 2, 8})

    def test_bad_sample_point(self):
        region = dict(self.regions[0], text_point=[-1, 10])
        with self.assertRaises(ValueError):
            self.analyzer.analyze_screenshot(self.path, [region])


class VideoTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.directory = Path(self.tmp.name)
        self.analyzer = VisualAnalyzer()

    def tearDown(self):
        self.tmp.cleanup()

    def write_video(self, path: Path, flash: bool) -> None:
        # MJPG is broadly supported by OpenCV builds. Flashing generated only
        # inside temporary test files, not shipped as a video sample.
        writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (160, 90))
        if not writer.isOpened():
            self.skipTest("No MJPG video writer is installed")
        for index in range(30):
            value = (250 if index % 2 else 10) if flash else 70
            writer.write(np.full((90, 160, 3), value, dtype=np.uint8))
        writer.release()

    def test_detect_rapid_brightness_changes(self):
        video = self.directory / "test_flash.avi"
        self.write_video(video, flash=True)
        analyzed = self.analyzer.detect_flashing(video)
        self.assertTrue(analyzed["rule_triggered"])
        self.assertGreaterEqual(analyzed["max_transitions_in_one_second"], 4)

    def test_constant_video_does_not_trigger(self):
        video = self.directory / "test_stable.avi"
        self.write_video(video, flash=False)
        analyzed = self.analyzer.detect_flashing(video)
        self.assertFalse(analyzed["rule_triggered"])
        self.assertEqual(analyzed["max_transitions_in_one_second"], 0)

    def test_frame_extraction(self):
        video = self.directory / "test.avi"
        self.write_video(video, flash=False)
        frames = self.analyzer.extract_frames(video, self.directory / "frames", every_seconds=1.0)
        self.assertEqual(len(frames), 3)
        self.assertTrue(all(Path(item["file"]).is_file() for item in frames))


class IntegrationTests(unittest.TestCase):
    def test_end_to_end_config(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "results"
            results = run_config(ROOT / "examples" / "demo_config.json", out)
            self.assertEqual(len(results["findings"]), 1)
            self.assertEqual(results["findings"][0]["rule_id"], 1)
            file_results = json.loads((out / "visual_analysis_results.json").read_text())
            self.assertEqual(len(file_results["facts"]), 2)
            self.assertTrue(Path(file_results["images"][0]["annotated_image"]).exists())


if __name__ == "__main__":
    unittest.main()
