# Visual processing backend handoff

The visual module is framework-independent. Install the existing `requirements.txt` dependencies and install Tesseract OCR separately. On Windows, set `TESSERACT_CMD` to the executable path if it is not on PATH.

## Backend entrypoint

```python
from visual_accessibility.integration import analyze_media

visual = analyze_media(
    image_paths=[saved_screenshot_path],
    video_paths=[saved_gameplay_path],
    output_dir=private_results_directory,
)
```

Pass only server-owned, validated local files, not client-supplied paths. Arguments can be empty lists. Run in a bounded worker for production-style uploads; the caller must enforce file size, image dimensions, video length, number of files, authorization and artifact retention. Output uses unique request subdirectories. The returned dictionary is for **internal** use; remove or map internal absolute paths (including nested video evidence and artifact paths) to authorized URLs before returning any response to a browser. The adapter does not implement upload handling or Flask routes.

## Proposed inference interface

- `facts`: per-region/per-video observations with `rule_id` (integer), `feature`, `source`, `rule_triggered` (boolean), and `evidence`. Source includes a request-local `media_id`.
- `findings`: provisional triggered observations with `rule_id`, `category`, `severity`, `recommendation`, `source`, `evidence`, and `review_required`.
- `rule_summary`: counts and status for R1, R2, R4, R8, R10. `potential_issue` = at least one flagged observation; `no_issue_detected` = observations exist but none flagged; `not_assessed` = no observations. Never interpret these as a game-wide compliance decision. Warnings/errors can indicate incomplete coverage even if some observations exist.
- `warnings` and `errors`: incomplete or failed analyses. Missing Tesseract/no recognized text does not indicate a pass. The adapter continues after a bad upload.
- `images` and `videos`: raw analysis details and internal artifact paths.

R1/R2 are OCR-assisted estimates (4.5:1 contrast screening and configurable 16-pixel size screening in the existing CLI); R4 screens up to 30 seconds for repeated brightness changes. R8/R10 are not assessed by the automatic adapter; use questionnaire/manual evidence. R8 also has manual-region support in the original CLI. The inference engine should group candidate findings by rule for presentation while retaining individual evidence and avoid treating repeated OCR findings as independent confirmed violations. Severity is provisional; expert review is required.

The schema is a proposed handoff, not an agreed team API. Coordinate field names, review status, questionnaire mappings, and deduplication with backend and inference developers. No Flask or inference engine files were modified.

## Verify

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m visual_accessibility run --config examples/demo_config.json --output results
```

The CLI continues to use the original JSON schema and saves its report. The backend adapter returns a dictionary rather than writing a combined report; the backend can serialize it itself after handling private paths. The tests cover the adapter with real image/video decoding and mocked OCR, plus the original 22 tests.
