# Optional automatic screenshot screening

Install Tesseract OCR separately and ensure `tesseract` is on PATH, or set the
`TESSERACT_CMD` environment variable to its executable path. English language data
is required. No new Python dependencies are required.

```powershell
.\.venv\Scripts\python.exe -m visual_accessibility run --config examples/auto_config.json --output results/auto
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

For backend integration, `from visual_accessibility import analyze_auto_screenshot`
provides a function accepting the screenshot path and an optional annotated-output
path. Its observations and findings use the existing rule ID and evidence format.
The CLI enables automatic screening when no manually marked regions are provided;
set `auto_text` explicitly to override this behavior. Existing manual configurations
continue to work. If OCR is unavailable, the CLI emits a warning and uses manual
regions if supplied.

R1: The algorithm estimates text/background colors from OCR line boxes and their
surroundings, then applies a 4.5:1 contrast threshold. Textured backgrounds may
be skipped, and OCR can miss low-contrast or stylized text.

R2: The default 16-pixel text-box height is an adjustable screening heuristic, not
an accessibility standard. Actual readability depends on display scale, font,
viewing distance and user needs. All findings require human review. A missing
finding is not evidence that the interface is accessible.
