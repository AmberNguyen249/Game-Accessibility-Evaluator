"""Run: python -m visual_accessibility run --config examples/demo_config.json --output results"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .pipeline import analyze_config


def run_config(config_path: Path, output_dir: Path) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    results = analyze_config(config, output_dir, config_path.parent)
    report = output_dir / "visual_analysis_results.json"
    report.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description="Game Accessibility Evaluator: visual analysis")
    command = parser.add_subparsers(dest="command", required=True)
    run = command.add_parser("run", help="Analyze screenshots and video from a JSON configuration")
    run.add_argument("--config", required=True, type=Path, help="JSON config (paths relative to config file)")
    run.add_argument("--output", type=Path, default=Path("results"), help="Output folder")
    args = parser.parse_args()
    if args.command == "run":
        result = run_config(args.config, args.output)
        print(f"Analyzed {len(result['images'])} image(s) and {len(result['videos'])} video(s)")
        print(f"Potential findings: {len(result['findings'])}")
        for issue in result["findings"]:
            print(f"  Rule {issue['rule_id']}: {issue['recommendation']}")
        for warning in result["warnings"]:
            print(f"Warning: {warning}")
        print(f"Results saved to {args.output.resolve() / 'visual_analysis_results.json'}")


if __name__ == "__main__":
    main()
