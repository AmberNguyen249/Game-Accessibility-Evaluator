# Knowledge Base and Inference Engine

**Owner:** Anthony Johnson

Applies the expert accessibility rules (R1–R10, plus combination rules C1–C4
added in Milestone 3) to questionnaire answers and media analysis results, and
returns prioritized findings with recommendations.

## What you can import

```python
from expert_system import InferenceEngine, KnowledgeBase, QUESTIONNAIRE_FACTS
```

| Import | What it does |
|---|---|
| `InferenceEngine` | Runs the evaluation. `InferenceEngine().evaluate(answers, [module_outputs])` returns the results dict. |
| `KnowledgeBase` | Loads and validates the rules in `rules.json` (used by the engine automatically). |
| `QUESTIONNAIRE_FACTS` | The 10 questionnaire field names, mapped to their rules (e.g. `"missing_subtitles": "R3"`). |

## Usage

```python
engine = InferenceEngine()
answers = {k: request.form.get(k, "unknown") for k in QUESTIONNAIRE_FACTS}
result = engine.evaluate(answers, [visual_results])
```

- `answers`: each field is `"yes"`, `"no"`, or `"unknown"`
- module outputs: results from `visual_accessibility.integration.analyze_media()`, or any module returning `{"module", "facts", "warnings", "errors"}` in the same format

`result` contains the fields the frontend uses: `findings`, `rules_assessed`,
`rules_total`, `unknown_rules`, `total_issues`, `high_priority`,
`execution_time`, and `media_evidence`.

To change rules, severities, or recommendations, edit `rules.json`.

## Testing

```bash
python -m pytest tests/test_inference_engine.py -v
python -m expert_system --answer missing_subtitles=yes --answer audio_interference=yes
```
