"""Command-line runner, useful for testing and report screenshots.

NOTE: This file exists so the knowledge base and inference engine can be
tested on their own, without the website or the Flask backend. It runs the
engine on questionnaire answers (and optionally real screenshots/videos through
the visual analysis module) and prints the findings and the rule-firing trace.

Examples:
  python -m expert_system --answer missing_subtitles=yes --answer audio_interference=yes
  python -m expert_system --image examples/sample_game_ui.png --answer fixed_controls=no
  python -m expert_system --answers answers.json --json
"""
from __future__ import annotations

import argparse
import json
import sys
import tempfile

from .inference_engine import InferenceEngine
from .knowledge_base import QUESTIONNAIRE_FACTS


def _print_report(result: dict) -> None:
    print(f"Rules assessed: {result['rules_assessed']}/{result['rules_total']}"
          f"   Issues: {result['total_issues']}   High priority: {result['high_priority']}"
          f"   Time: {result['execution_time']} s")
    if result["unknown_rules"]:
        print(f"Not assessed: {', '.join(result['unknown_rules'])}")
    print("\nInference trace:")
    for step in result["inference_trace"]:
        print(f"  {step['step']:>2}. pass {step['pass']}  {step['rule']:<4} IF {' & '.join(step['matched'])}"
              f"  ->  {step['action']}")
    print("\nFindings:")
    for f in result["findings"]:
        escalated = f"  (escalated by {', '.join(f['escalated_by'])})" if f["escalated_by"] else ""
        print(f"  [{f['severity']}] {f['rule_id']}: {f['issue']}{escalated}")
        print(f"      Evidence: {f['evidence']}")
        print(f"      Recommendation: {f['recommendation']}")
    if result["warnings"]:
        print("\nWarnings:")
        for w in result["warnings"]:
            print(f"  - {w}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m expert_system", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--answers", help="JSON file of questionnaire answers (yes/no/unknown)")
    parser.add_argument("--answer", action="append", default=[], metavar="FIELD=VALUE",
                        help=f"one answer; fields: {', '.join(QUESTIONNAIRE_FACTS)}")
    parser.add_argument("--image", action="append", default=[], help="screenshot to analyze")
    parser.add_argument("--video", action="append", default=[], help="gameplay video to analyze")
    parser.add_argument("--json", action="store_true", help="print the full JSON result")
    args = parser.parse_args(argv)

    answers: dict[str, str] = {}
    if args.answers:
        with open(args.answers, encoding="utf-8") as f:
            answers.update(json.load(f))
    for item in args.answer:
        key, _, value = item.partition("=")
        if key not in QUESTIONNAIRE_FACTS:
            parser.error(f"unknown questionnaire field '{key}'")
        answers[key] = value

    modules = []
    if args.image or args.video:
        from visual_accessibility.integration import analyze_media
        with tempfile.TemporaryDirectory() as tmp:
            modules.append(analyze_media(image_paths=args.image, video_paths=args.video, output_dir=tmp))

    result = InferenceEngine().evaluate(answers, modules)
    if args.json:
        json.dump(result, sys.stdout, indent=2)
        print()
    else:
        _print_report(result)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
