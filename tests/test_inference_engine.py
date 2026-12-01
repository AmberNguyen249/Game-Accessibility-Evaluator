import json
import tempfile
import unittest
from pathlib import Path

import cv2
import numpy as np

from expert_system import InferenceEngine, KnowledgeBase, KnowledgeBaseError, QUESTIONNAIRE_FACTS


def visual_output(*facts, warnings=(), errors=()):
    return {"module": "visual_analysis", "facts": list(facts),
            "warnings": list(warnings), "errors": list(errors)}


def contrast_fact(ratio, region="ocr_1", image="hud.png"):
    return {"rule_id": 1, "feature": "ui_text_contrast", "rule_triggered": ratio < 4.5,
            "source": {"image": image, "region_id": region, "media_id": "images_1"},
            "evidence": {"text": "HP", "contrast_ratio": ratio, "required_ratio": 4.5,
                         "bbox": [1, 2, 3, 4], "image": "/server/private/path/hud.png"}}


class KnowledgeBaseTests(unittest.TestCase):
    def test_loads_all_ten_rules(self):
        kb = KnowledgeBase.from_file()
        self.assertEqual([f"R{i}" for i in range(1, 11)], [r.id for r in kb.rules])
        self.assertEqual(4, len(kb.combination_rules))

    def test_every_questionnaire_field_maps_to_its_rule(self):
        kb = KnowledgeBase.from_file()
        for fact, rule_id in QUESTIONNAIRE_FACTS.items():
            self.assertEqual([fact], kb.get_rule(rule_id).condition.facts)

    def test_rejects_invalid_severity(self):
        bad = {"rules": [{"id": "R1", "issue": "x", "category": "Visual", "severity": "Extreme",
                          "recommendation": "y", "condition": {"all": [{"fact": "a", "is": True}]}}]}
        with self.assertRaises(KnowledgeBaseError):
            KnowledgeBase().load_dict(bad)

    def test_rejects_combination_on_unknown_rule(self):
        data = {"rules": [], "combination_rules": [
            {"id": "C9", "condition": {"all": [{"fact": "finding:R99", "is": True}]},
             "escalate": {"rules": ["R99"], "severity": "High"}}]}
        with self.assertRaises(KnowledgeBaseError):
            KnowledgeBase().load_dict(data)


class QuestionnaireInferenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = InferenceEngine()

    def test_each_rule_fires_from_its_question(self):
        for fact, rule_id in QUESTIONNAIRE_FACTS.items():
            result = self.engine.evaluate({fact: "yes"})
            self.assertEqual([rule_id], [f["rule_id"] for f in result["findings"]], fact)

    def test_no_answers_means_nothing_assessed(self):
        result = self.engine.evaluate({})
        self.assertEqual([], result["findings"])
        self.assertEqual(0, result["rules_assessed"])
        self.assertEqual(10, len(result["unknown_rules"]))

    def test_no_answer_is_assessed_without_finding(self):
        result = self.engine.evaluate({"fixed_controls": "no", "low_contrast": "unknown"})
        self.assertEqual([], result["findings"])
        self.assertEqual(1, result["rules_assessed"])
        self.assertIn("R1", result["unknown_rules"])
        self.assertNotIn("R5", result["unknown_rules"])

    def test_combination_rule_chains_and_escalates(self):
        result = self.engine.evaluate({"missing_subtitles": "yes", "audio_interference": "yes"})
        by_id = {f["rule_id"]: f for f in result["findings"]}
        self.assertEqual("High", by_id["R9"]["severity"])
        self.assertEqual("Medium", by_id["R9"]["base_severity"])
        self.assertEqual(["C2"], by_id["R9"]["escalated_by"])
        self.assertEqual(["R3", "R9", "C2"], [s["rule"] for s in result["inference_trace"]])

    def test_combination_needs_both_findings(self):
        result = self.engine.evaluate({"fixed_controls": "yes", "rapid_button_presses": "no"})
        self.assertEqual([], result["combinations"])
        self.assertEqual("Medium", result["findings"][0]["severity"])

    def test_findings_sorted_high_first_and_counts(self):
        result = self.engine.evaluate({"unclear_labels": "yes", "excessive_flashing": "yes",
                                       "fixed_time_limits": "yes"})
        self.assertEqual(["R4", "R7", "R8"], [f["rule_id"] for f in result["findings"]])
        self.assertEqual(3, result["total_issues"])
        self.assertEqual(1, result["high_priority"])

    def test_human_only_findings_do_not_require_review(self):
        finding = self.engine.evaluate({"fixed_controls": "yes"})["findings"][0]
        self.assertFalse(finding["review_required"])
        self.assertEqual(["questionnaire"], finding["sources"])


class VisualInferenceTests(unittest.TestCase):
    def setUp(self):
        self.engine = InferenceEngine()

    def test_repeated_ocr_hits_become_one_grouped_finding(self):
        output = visual_output(contrast_fact(2.0, "ocr_1"), contrast_fact(3.1, "ocr_2"),
                               contrast_fact(9.0, "ocr_3"))
        result = self.engine.evaluate({}, [output])
        self.assertEqual(1, result["total_issues"])
        finding = result["findings"][0]
        self.assertEqual("R1", finding["rule_id"])
        self.assertTrue(finding["review_required"])
        self.assertIn("2 of 3 text regions", finding["evidence"])
        self.assertIn("2.00:1", finding["evidence"])
        self.assertEqual(2, len(finding["evidence_details"]))

    def test_visual_pass_counts_as_assessed(self):
        result = self.engine.evaluate({}, [visual_output(contrast_fact(8.0))])
        self.assertEqual([], result["findings"])
        self.assertEqual("no_issue_detected", result["rule_status"][0]["status"])

    def test_conflict_keeps_finding_and_flags_for_review(self):
        result = self.engine.evaluate({"low_contrast": "no"}, [visual_output(contrast_fact(2.0))])
        finding = result["findings"][0]
        self.assertTrue(finding["conflict"])
        self.assertTrue(finding["review_required"])
        self.assertEqual(["questionnaire", "visual_analysis"], finding["sources"])

    def test_internal_paths_are_not_exposed(self):
        result = self.engine.evaluate({}, [visual_output(contrast_fact(2.0))])
        text = json.dumps(result, allow_nan=False)
        self.assertNotIn("/server/private", text)
        self.assertNotIn("bbox", text)

    def test_warnings_and_errors_are_reported(self):
        output = visual_output(warnings=["hud.png: No text recognized"],
                               errors=[{"filename": "bad.png", "message": "Media could not be analyzed"}])
        result = self.engine.evaluate({}, [output])
        self.assertEqual(2, len(result["warnings"]))
        self.assertEqual("Analysis warning", result["media_evidence"][-1]["source"])

    def test_malformed_facts_are_ignored(self):
        output = visual_output({"rule_id": "abc", "rule_triggered": True},
                               {"rule_id": 99, "rule_triggered": True},
                               {"rule_id": 1, "rule_triggered": "maybe"})
        self.assertEqual(0, self.engine.evaluate({}, [output])["rules_assessed"])


class EndToEndVisualTests(unittest.TestCase):
    """Runs Isaac's real visual module on a generated flashing video."""

    def test_flashing_video_triggers_r4(self):
        from visual_accessibility.integration import analyze_media
        with tempfile.TemporaryDirectory() as tmp:
            video = Path(tmp) / "flash.avi"
            writer = cv2.VideoWriter(str(video), cv2.VideoWriter_fourcc(*"MJPG"), 30, (64, 48))
            for i in range(90):  # 3 seconds alternating black/white every 3 frames (5 Hz)
                writer.write(np.full((48, 64, 3), 255 if (i // 3) % 2 else 0, np.uint8))
            writer.release()
            visual = analyze_media(video_paths=[video], output_dir=Path(tmp) / "out")
        result = InferenceEngine().evaluate({}, [visual])
        finding = next(f for f in result["findings"] if f["rule_id"] == "R4")
        self.assertEqual("High", finding["severity"])
        self.assertIn("flash.avi", finding["evidence"])
        json.dumps(result, allow_nan=False)


if __name__ == "__main__":
    unittest.main()
