# Rule 4: rapid brightness transitions

`VisualAnalyzer.detect_flashing(path)` checks the whole video frame and a 4-by-4 grid for repeated, directionally alternating brightness changes within rolling one-second windows. Existing JSON fields are preserved; `peak_region` reports a normalized `[x, y, width, height]` rectangle, and global/local counts are reported separately.

The defaults screen the first 30 seconds using a grayscale difference of 0.30, a changed fraction of 0.25 globally or 0.35 within a tile, and four alternating transitions per second. These are adjustable engineering heuristics, not WCAG or medical safety thresholds; a transition is not a complete flash cycle. Low FPS generates a warning. Small, red or gradual effects, motion, cuts, and variable frame rates can affect accuracy. Human review is required; absence of a finding is not evidence of photosensitivity safety.

To analyze your own recorded gameplay, create a JSON configuration with `videos: [{"path": "gameplay.mp4"}]` (JSON key names must be quoted), and optionally `video_analysis: {"max_seconds": 30, "grid_size": 4, "local_changed_fraction": 0.35}`. Paths are relative to the configuration file. Run `python -m visual_accessibility run --config path/to/config.json --output results/video`. Automated tests create temporary synthetic clips for numerical evaluation only; do not play those test clips.
