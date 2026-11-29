"""Run: python -m visual_accessibility run --config examples/demo_config.json --output results"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from .analyzer import VisualAnalyzer


def run_config(config_path: Path, output_dir: Path) -> dict[str, Any]:
    config_path = config_path.resolve()
    config = json.loads(config_path.read_text(encoding="utf-8"))
    output_dir = output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    analyzer = VisualAnalyzer()
    results: dict[str, Any] = {
        "module": "visual_analysis",
        "schema_version": "0.1",
        "images": [],
        "videos": [],
        "facts": [],
        "findings": [],
        "warnings": [],
    }

    def resolve(value: str) -> Path:
        path = Path(value)
        return path if path.is_absolute() else config_path.parent / path

    for i, item in enumerate(config.get("images", []), start=1):
        image = resolve(item["path"])
        annotation = output_dir / "annotated" / f"image_{i:02d}_{image.stem}.png"
        analyzed = analyzer.analyze_screenshot(
            image, item.get("text_regions", []), annotated_output=annotation,
        )
        results["images"].append(analyzed)
        results["facts"].extend(analyzed["observations"])
        results["findings"].extend(analyzed["findings"])
        if not item.get("text_regions"):
            results["warnings"].append(f"{image.name}: no text regions were marked; no contrast evaluation performed")

    video_defaults = config.get("video_analysis", {})
    for i, item in enumerate(config.get("videos", []), start=1):
        video = resolve(item["path"])
        extraction = analyzer.extract_frames(
            video,
            output_dir / "frames" / f"video_{i:02d}_{video.stem}",
            every_seconds=float(item.get("every_seconds", video_defaults.get("every_seconds", 2.0))),
            max_frames=int(item.get("max_frames", video_defaults.get("max_frames", 12))),
        )
        flashes = analyzer.detect_flashing(
            video,
            luminance_delta=float(video_defaults.get("luminance_delta", 0.30)),
            min_changed_fraction=float(video_defaults.get("min_changed_fraction", 0.25)),
            transitions_per_second=int(video_defaults.get("transitions_per_second", 4)),
            max_seconds=float(video_defaults.get("max_seconds", 30.0)),
        )
        results["videos"].append({"video": str(video), "extracted_frames": extraction, "flashing_check": flashes})
        results["facts"].append({
            "feature": flashes["feature"],
            "rule_id": 4,
            "rule_triggered": flashes["rule_triggered"],
            "source": {"video": video.name},
            "evidence": flashes,
        })
        if flashes["rule_triggered"]:
            results["findings"].append({
                "rule_id": 4,
                "category": "rapid_visual_effects",
                "severity": "high",  # provisional until an expert checks the footage
                "review_required": True,
                "source": {"video": video.name, "time_seconds": flashes["peak_time_seconds"]},
                "recommendation": "Review this sequence and consider reducing or removing flashing effects.",
                "evidence": flashes,
            })
        if flashes["truncated"]:
            results["warnings"].append(
                f"{video.name}: flashing analysis sampled only the first {flashes['seconds_analyzed']} seconds"
            )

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
        print(f"Results saved to {args.output.resolve() / 'visual_analysis_results.json'}")


if __name__ == "__main__":
    main()
