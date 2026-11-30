"""Screenshot / video inspection for the Game Accessibility Evaluator.

Produces visual observations and potential rule matches. The module intentionally
avoids claiming that automated checks replace a human accessibility review.
"""

from __future__ import annotations

from collections import deque
from pathlib import Path
from typing import Any

import cv2
import numpy as np


# These two functions implement the standard sRGB relative luminance / contrast math.
def relative_luminance(rgb: tuple[int, int, int] | list[int]) -> float:
    """Compute relative luminance for an RGB color with 8-bit channels."""
    if len(rgb) != 3 or any(not (0 <= int(c) <= 255) for c in rgb):
        raise ValueError("RGB colors must contain three integers from 0 to 255")
    channels = np.asarray(rgb, dtype=np.float64) / 255.0
    linear = np.where(
        channels <= 0.04045,
        channels / 12.92,
        ((channels + 0.055) / 1.055) ** 2.4,
    )
    return float(linear @ np.array([0.2126, 0.7152, 0.0722]))


def contrast_ratio(foreground_rgb: tuple[int, int, int] | list[int],
                   background_rgb: tuple[int, int, int] | list[int]) -> float:
    """Return the WCAG-style contrast ratio; always between 1:1 and 21:1."""
    foreground = relative_luminance(foreground_rgb)
    background = relative_luminance(background_rgb)
    lighter, darker = max(foreground, background), min(foreground, background)
    return (lighter + 0.05) / (darker + 0.05)


def _read_image(path: str | Path) -> np.ndarray:
    """Read Windows/non-ASCII paths without assuming ASCII file names."""
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Image not found: {path}")
    raw = np.fromfile(str(path), dtype=np.uint8)
    image = cv2.imdecode(raw, cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f"Could not decode image: {path}")
    return image


def _write_image(path: str | Path, image: np.ndarray) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    ext = path.suffix.lower() or ".png"
    ok, encoded = cv2.imencode(ext, image)
    if not ok:
        raise OSError(f"Could not encode image: {path}")
    encoded.tofile(str(path))


def _rgb_at(image: np.ndarray, point: list[int] | tuple[int, int]) -> list[int]:
    if len(point) != 2:
        raise ValueError(f"Sample point must be [x, y], got {point}")
    x, y = map(int, point)
    height, width = image.shape[:2]
    if not (0 <= x < width and 0 <= y < height):
        raise ValueError(f"Point {(x, y)} outside image bounds {width}x{height}")
    return [int(c) for c in image[y, x, ::-1]]  # BGR -> RGB


class VisualAnalyzer:
    """Evaluates screenshot annotations and samples game videos.

    A text pixel and background pixel must be intentionally chosen by a person
    (they are not inferred by OCR). This makes Rule 1 measurable and auditable.
    """

    def analyze_screenshot(
        self,
        image_path: str | Path,
        regions: list[dict[str, Any]],
        annotated_output: str | Path | None = None,
    ) -> dict[str, Any]:
        """Analyze text/background contrast for manually marked UI text regions.

        Each region needs: id, text_point: [x,y], background_point: [x,y].
        Optional: bbox: [x,y,width,height], essential: bool (defaults to True),
        contrast_threshold: float (defaults to 4.5).
        """
        image_path = Path(image_path)
        image = _read_image(image_path)
        overlay = image.copy()
        observations: list[dict[str, Any]] = []
        findings: list[dict[str, Any]] = []
        for index, region in enumerate(regions):
            label = str(region.get("id", f"region_{index + 1}"))
            if "text_point" not in region or "background_point" not in region:
                raise ValueError(f"Region {label}: text_point and background_point are required")
            fg = _rgb_at(image, region["text_point"])
            bg = _rgb_at(image, region["background_point"])
            threshold = float(region.get("contrast_threshold", 4.5))
            if threshold <= 1 or threshold > 21:
                raise ValueError(f"Region {label}: contrast_threshold must be in (1, 21]")
            essential = bool(region.get("essential", True))
            ratio = contrast_ratio(fg, bg)
            insufficient = ratio < threshold
            source = {"image": image_path.name, "region_id": label}
            evidence: dict[str, Any] = {
                "text_rgb": fg,
                "background_rgb": bg,
                "text_point": region["text_point"],
                "background_point": region["background_point"],
                "contrast_ratio": round(ratio, 3),
                "required_ratio": threshold,
                "essential": essential,
            }
            if "bbox" in region:
                if len(region["bbox"]) != 4:
                    raise ValueError(f"Region {label}: bbox must be [x, y, width, height]")
                x, y, w, h = map(int, region["bbox"])
                if w <= 0 or h <= 0:
                    raise ValueError(f"Region {label}: bbox width/height must be positive")
                evidence["bbox"] = [x, y, w, h]
                border = (0, 0, 255) if insufficient and essential else (0, 180, 0)
                cv2.rectangle(overlay, (x, y), (x + w, y + h), border, 2)
                cv2.putText(
                    overlay, f"{label}: {ratio:.2f}:1", (max(0, x), max(16, y - 7)),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.47, border, 1, cv2.LINE_AA,
                )
            for key, color in [("text_point", (255, 0, 255)), ("background_point", (0, 255, 255))]:
                p = tuple(map(int, region[key]))
                cv2.circle(overlay, p, 3, color, -1)
            observations.append({
                "feature": "ui_text_contrast",
                "source": source,
                "rule_id": 1,
                "rule_triggered": bool(essential and insufficient),
                "evidence": evidence,
            })
            if essential and insufficient:
                findings.append({
                    "rule_id": 1,
                    "category": "visual_text_contrast",
                    "severity": "medium",  # provisional; an expert can reprioritize
                    "review_required": True,
                    "source": source,
                    "recommendation": "Increase contrast between essential UI text and its background.",
                    "evidence": evidence,
                })
            # Rules 2 and 8 need human context; record explicit answers as facts
            # so a separate inference engine can consume them consistently.
            if "readable_at_intended_size" in region:
                readable = bool(region["readable_at_intended_size"])
                observations.append({
                    "feature": "text_readable_at_intended_size",
                    "source": source,
                    "rule_id": 2,
                    "rule_triggered": bool(essential and not readable),
                    "evidence": {"readable_at_intended_size": readable, "assessment": "human supplied"},
                })
                if essential and not readable:
                    findings.append({
                        "rule_id": 2,
                        "category": "visual_text_readability",
                        "severity": "medium",
                        "review_required": True,
                        "source": source,
                        "recommendation": "Use larger text or provide adjustable text scaling.",
                        "evidence": {"readable_at_intended_size": False, "assessment": "human supplied"},
                    })
            if "has_clear_label" in region:
                clear = bool(region["has_clear_label"])
                observations.append({
                    "feature": "interface_has_clear_label",
                    "source": source,
                    "rule_id": 8,
                    "rule_triggered": bool(essential and not clear),
                    "evidence": {"has_clear_label": clear, "assessment": "human supplied"},
                })
                if essential and not clear:
                    findings.append({
                        "rule_id": 8,
                        "category": "interface_label_clarity",
                        "severity": "medium",
                        "review_required": True,
                        "source": source,
                        "recommendation": "Provide descriptive labels, tooltips, or consistent icons.",
                        "evidence": {"has_clear_label": False, "assessment": "human supplied"},
                    })
        if annotated_output is not None:
            _write_image(annotated_output, overlay)
        return {
            "image": str(image_path),
            "width": int(image.shape[1]),
            "height": int(image.shape[0]),
            "observations": observations,
            "findings": findings,
            "annotated_image": str(annotated_output) if annotated_output else None,
        }

    def extract_frames(
        self,
        video_path: str | Path,
        output_dir: str | Path,
        every_seconds: float = 2.0,
        max_frames: int = 12,
    ) -> list[dict[str, Any]]:
        """Save frames sampled from a video for later screenshot/UI review."""
        if every_seconds <= 0 or max_frames < 1:
            raise ValueError("every_seconds must be > 0 and max_frames >= 1")
        video_path = Path(video_path)
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise ValueError(f"Could not open video: {video_path}")
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not np.isfinite(fps) or fps <= 0:
                raise ValueError("Video FPS metadata is unavailable")
            extracted: list[dict[str, Any]] = []
            index = 0
            next_sample_sec = 0.0
            while len(extracted) < max_frames:
                ok, frame = cap.read()
                if not ok:
                    break
                sec = index / fps
                if sec + (0.5 / fps) >= next_sample_sec:
                    out = output_dir / f"{video_path.stem}_frame_{len(extracted):03d}_{sec:.2f}s.png"
                    _write_image(out, frame)
                    extracted.append({"time_seconds": round(sec, 3), "file": str(out)})
                    next_sample_sec += every_seconds
                index += 1
            return extracted
        finally:
            cap.release()

    def detect_flashing(
        self,
        video_path: str | Path,
        luminance_delta: float = 0.30,
        min_changed_fraction: float = 0.25,
        transitions_per_second: int = 4,
        max_seconds: float = 30.0,
        grid_size: int = 4,
        local_changed_fraction: float = 0.35,
    ) -> dict[str, Any]:
        """Screen for repeated brightness reversals, globally and within tiles.

        Thresholds are configurable heuristics, not formal flash safety criteria.
        A transition is not a complete flash cycle. Timestamps assume constant FPS.
        """
        if not (0 < luminance_delta <= 1 and 0 < min_changed_fraction <= 1
                and 0 < local_changed_fraction <= 1):
            raise ValueError("Brightness and changed-fraction thresholds must be in (0, 1]")
        if not (1 <= grid_size <= 8 and transitions_per_second >= 2
                and np.isfinite(max_seconds) and max_seconds > 0):
            raise ValueError("Invalid grid size, transition threshold or duration")
        video_path = Path(video_path)
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            cap.release()
            raise ValueError(f"Could not open video: {video_path}")
        try:
            fps = float(cap.get(cv2.CAP_PROP_FPS))
            if not np.isfinite(fps) or fps <= 0:
                raise ValueError("Video FPS metadata is unavailable")
            width, height = 160, 96
            # Include the full frame and individual normalized screen tiles.
            regions = [(0, 0, width, height, min_changed_fraction)]
            for row in range(grid_size):
                for col in range(grid_size):
                    regions.append((col * width // grid_size, row * height // grid_size,
                                    (col + 1) * width // grid_size,
                                    (row + 1) * height // grid_size, local_changed_fraction))
            queues = [deque() for _ in regions]
            directions = [0] * len(regions)
            last_times = [-float("inf")] * len(regions)
            maxima = [0] * len(regions)
            prev_luma = None
            frame_idx = 0
            max_count = 0
            peak_at = None
            peak_region = 0
            event_times = []
            ended_naturally = False
            while frame_idx / fps < max_seconds:
                ok, frame = cap.read()
                if not ok:
                    ended_naturally = True
                    break
                luma = cv2.cvtColor(cv2.resize(frame, (width, height), interpolation=cv2.INTER_AREA),
                                    cv2.COLOR_BGR2GRAY).astype(np.float32) / 255.0
                timestamp = frame_idx / fps
                any_event = False
                if prev_luma is not None:
                    delta = luma - prev_luma
                    brighter = delta >= luminance_delta
                    darker = delta <= -luminance_delta
                    for i, (x0, y0, x1, y1, fraction) in enumerate(regions):
                        events = queues[i]
                        while events and timestamp - events[0] >= 1.0:
                            events.popleft()
                        up = float(brighter[y0:y1, x0:x1].mean())
                        down = float(darker[y0:y1, x0:x1].mean())
                        # A direction needs substantial area and must dominate the opposite change.
                        direction = 1 if up >= fraction and up > down else (
                            -1 if down >= fraction and down > up else 0)
                        if direction and (direction != directions[i] or timestamp - last_times[i] >= 1.0):
                            events.append(timestamp)
                            directions[i] = direction
                            last_times[i] = timestamp
                            any_event = True
                        maxima[i] = max(maxima[i], len(events))
                        if len(events) > max_count:
                            max_count, peak_at, peak_region = len(events), timestamp, i
                if any_event and len(event_times) < 40:
                    event_times.append(round(timestamp, 3))
                prev_luma = luma
                frame_idx += 1
            if frame_idx == 0:
                raise ValueError(f"No readable video frames: {video_path}")
            flagged = max_count >= transitions_per_second
            x0, y0, x1, y1, _ = regions[peak_region]
            return {
                "video": str(video_path),
                "feature": "rapid_brightness_transitions",
                "rule_id": 4,
                "rule_triggered": flagged,
                "review_required": flagged or fps < 12 or frame_idx < 2,
                "max_transitions_in_one_second": max_count,
                "global_max_transitions_in_one_second": maxima[0],
                "local_max_transitions_in_one_second": max(maxima[1:]),
                "peak_time_seconds": round(peak_at, 3) if peak_at is not None else None,
                "peak_region": {"type": "full_frame" if peak_region == 0 else "tile",
                                "normalized_bbox": [x0 / width, y0 / height,
                                                    (x1-x0) / width, (y1-y0) / height]}
                               if peak_at is not None else None,
                "sample_transition_times_seconds": event_times,
                "seconds_analyzed": round(frame_idx / fps, 3),
                "fps": fps,
                "truncated": not ended_naturally,
                "warnings": ["Low frame rate; fast effects may be missed."] if fps < 12 else [],
                "thresholds": {
                    "luminance_delta": luminance_delta,
                    "min_changed_fraction": min_changed_fraction,
                    "transitions_per_second": transitions_per_second,
                    "grid_size": grid_size,
                    "local_changed_fraction": local_changed_fraction,
                },
                "limitation": "Global and tiled brightness heuristic; not a formal photosensitivity safety assessment. Motion and cuts may trigger; small, red, or gradual flashes may be missed. No finding does not establish safety.",
            }
        finally:
            cap.release()
