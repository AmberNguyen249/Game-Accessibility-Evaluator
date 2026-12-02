# Caleb's contribution: Audio and Controls

## Design

`AudioAnalyzer` measures PCM WAV samples and screens text/caption files. `ControlAnalyzer` evaluates action-level configuration. `analyze_audio_controls()` adapts both classes to the existing inference engine's `module`, `facts`, `warnings`, and `errors` contract. It also returns informational media evidence separately, so a measurement does not masquerade as a rule conclusion. The existing knowledge base owns recommendations, severity, and combination rules; no rule definitions are duplicated or changed.

| Rule | Feature | Evidence needed |
|---|---|---|
| R3 | Missing captions | Human-observed spoken dialogue and whether all spoken dialogue has captions |
| R5 | Fixed controls | An essential action cannot be remapped |
| R6 | Required rapid presses | An essential action needs rapid presses and has no non-rapid alternative |
| R7 | Fixed time limits (related gameplay check) | Timed tasks exist, with no timing adjustment |
| R9 | Audio interference | Human-observed background audio masks dialogue or important cues |

An observation has `rule_id`, `feature`, `rule_triggered`, `source` and `evidence`. Contextual observations are marked `assessment: human supplied`. Unknown is represented by no fact, not by a false fact. Positive control findings need one confirmed essential action; a no-issue control observation requires an explicitly complete list and known safe settings for every essential action. No spoken dialogue or no timed tasks is left unassessed by the configuration adapter (the questionnaire can separately answer the rule). The existing engine preserves disagreements between questionnaire and configuration, and C2/C3 can raise the severity of compound findings.

## Files

- `audio_analyzer.py`: WAV RMS and peak levels (dBFS), full-scale sample percentage, duration, sample rate, channel count, loudest measured window timestamp; SRT/VTT timed cue counts and ranges, TXT word counts; contextual R3/R9 checks.
- `control_analyzer.py`: action-level remapping, rapid presses, alternatives, simultaneous-input review warnings, and timing adjustment checks.
- `common.py`: observation contract and strict nullable boolean validation.
- `integration.py`: safe file handling, optional video audio extraction, JSON configuration parsing, evidence cards, and per-file warnings.

## Run the demo

1. Activate your local Python virtual environment and install `requirements.txt`. No additional Python runtime package is required by these modules. Install FFmpeg separately and add it to PATH if you want audio extraction from uploaded gameplay videos. Standalone WAV analysis does not need FFmpeg.
2. Run `python app.py` at the project root and open `http://127.0.0.1:5000`.
3. Enter a game name. Upload `examples/audio_demo.wav` and `examples/caption_demo.srt` if desired. These are synthetic test media, not real game evidence.
4. At the bottom of Step 2 (Multimedia Uploads), expand **Optional audio and control configuration (JSON)** and paste `examples/audio_controls_config.json` into the text box. In Step 3, leave questionnaire answers at Unknown.
5. Select Evaluate Accessibility. The example configuration deliberately triggers R3, R5, R6, R7 and R9. C2 and C3 escalate the audio and motor barriers. The synthetic caption file does not disprove the separate configuration claim about actual in-game caption availability.
6. Review the multimedia evidence and the findings. The evidence section shows measured levels and caption cue counts; the findings identify the responsible configuration/action. Confirm or dismiss findings with the existing expert review controls.

To call the code directly from Python:

```python
import json
from pathlib import Path
from audio_controls import analyze_audio_controls
from expert_system import InferenceEngine

configuration = json.loads(Path('examples/audio_controls_config.json').read_text())
outputs = analyze_audio_controls(
    audio_paths=['examples/audio_demo.wav'],
    text_paths=['examples/caption_demo.srt'],
    configuration=configuration,
)
report = InferenceEngine().evaluate(module_outputs=outputs)
for output in outputs:
    report['media_evidence'].extend(output['media_evidence'])
print(json.dumps(report, indent=2))
```

The JSON configuration is optional. Each boolean can be `true`, `false`, `null` or omitted. For audio, `subtitles_available` means all spoken dialogue is subtitled; `background_interferes` means masking was observed, not simply that music is loud. Each control action must have a name, and `essential` identifies whether it is necessary for gameplay. `alternative_input` means a non-rapid alternative for that action; `actions_complete` means the list covers all essential actions. `timing_adjustable` means all relevant timed tasks can be adjusted. Simultaneous buttons are review warnings only, as there is no dedicated rule in the current knowledge base.

## Testing

```sh
python -m pip install pytest
python -m pytest -q tests/test_audio_controls.py
python -m pytest -q
```

New tests cover sample decoding, silence, full-scale samples, a 60-second limit, caption parsing, corrupt uploads, incomplete configurations, alternative inputs, five base rules, C2/C3, conflicts, optional video extraction and Flask multipart requests. All 58 project tests and 4 subtests passed in the implementation environment, including the FFmpeg test.

## Limitations and design choices

- The measured PCM volume is digital level relative to full scale, not physical sound-pressure level or perceptual loudness. Full-scale samples are a clipping indicator, not a definitive clipping finding.
- Audio analysis reads at most 60 seconds and supports uncompressed integer PCM WAV (8/16/24/32-bit, up to 8 channels, up to 192 kHz). Video audio extraction is optional, bounded to 60 seconds and 30 seconds of process time, and converts the first audio track to stereo 44.1 kHz PCM. Conversion can change levels.
- No speech recognition, source separation or automatic verification of caption availability/synchronization is implemented. R3 and R9 rely on contextual input or existing questionnaire answers. Caption parsing is a basic structural screen, not full standards validation.
- Controls are evaluated from user-supplied settings, not intercepted controller input or game binaries. Simultaneous inputs need review. No new inference rule or severity threshold is introduced.
- This is an accessibility screening aid, not formal certification. The browser UI was not manually exercised; backend multipart tests verify integration.
