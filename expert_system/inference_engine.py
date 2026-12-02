"""Forward-chaining inference engine for the Game Accessibility Evaluator.

Flow:
  1. Facts are collected into working memory from two kinds of sources:
     - the accessibility questionnaire (human answers: yes / no / unknown)
     - analysis modules such as visual_accessibility (automated observations)
  2. The engine repeatedly scans the knowledge base, firing every rule whose
     condition is satisfied. Firing a base rule asserts a new fact
     ("finding:R1"), which combination rules can then match on. Scanning stops
     when a full pass fires nothing new (a fixpoint).
  3. The fired rules become findings with severity, recommendation, and the
     evidence that supports them, in the format the frontend expects.

NOTE (Milestone 3 addition): combination rules C1-C4 were added beyond the ten
rules in the Milestone 2 design. They fire when certain base rules are
triggered together and raise those findings' severity, so the overall
assessment reflects compound barriers (e.g. no subtitles AND background audio
masking dialogue) rather than treating every issue in isolation. They are also
what makes the inference genuinely forward-chaining: they match on conclusions
("finding:R#") produced by earlier rules, not on raw input facts.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Any, Iterable

from .knowledge_base import (
    QUESTIONNAIRE_FACTS, RULE_NUMBER_TO_FACT, SEVERITY_LEVELS,
    Condition, KnowledgeBase,
)

QUESTIONNAIRE_SOURCE = "questionnaire"
MAX_EVIDENCE_ITEMS = 10

# Measurement fields that are safe and useful to show. Everything else from a
# module's raw evidence (file paths, artifact locations) is dropped.
_MEASUREMENT_KEYS = (
    "text", "contrast_ratio", "required_ratio", "text_height_pixels",
    "screening_height_pixels", "ocr_confidence", "readable_at_intended_size",
    "has_clear_label", "max_transitions_in_one_second", "peak_time_seconds",
    "seconds_analyzed", "assessment",
    "dialogue_present", "subtitles_available", "background_interferes",
    "remappable", "rapid_presses", "alternative_input",
    "timed_tasks_present", "timing_adjustable",
)


# --------------------------------------------------------------------------
# Working memory
# --------------------------------------------------------------------------

@dataclass
class FactSource:
    source: str            # "questionnaire", "visual_analysis", "inference", ...
    value: bool
    automated: bool        # True when produced by automated analysis
    summary: str           # one-line human-readable explanation
    details: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class Fact:
    name: str
    sources: list[FactSource] = field(default_factory=list)

    @property
    def value(self) -> bool:
        # Conservative policy: if any source reports a problem, the fact holds,
        # so a potential barrier is never silently discarded. Disagreements are
        # surfaced as conflicts for expert review instead.
        return any(s.value for s in self.sources)

    @property
    def conflict(self) -> bool:
        return len({s.value for s in self.sources}) > 1


class WorkingMemory:
    def __init__(self) -> None:
        self.facts: dict[str, Fact] = {}

    def assert_fact(self, name: str, source: FactSource) -> None:
        self.facts.setdefault(name, Fact(name)).sources.append(source)

    def known(self, name: str) -> bool:
        return name in self.facts

    def value(self, name: str) -> bool | None:
        fact = self.facts.get(name)
        return fact.value if fact else None


# --------------------------------------------------------------------------
# Converting inputs into facts
# --------------------------------------------------------------------------

def _parse_answer(raw: Any) -> bool | None:
    if isinstance(raw, bool):
        return raw
    text = str(raw).strip().lower()
    if text in ("yes", "y", "true", "1"):
        return True
    if text in ("no", "n", "false", "0"):
        return False
    return None  # "unknown", blank, or anything unexpected = not assessed


def _describe_source(source: dict[str, Any] | None) -> str:
    source = source or {}
    media = source.get("filename") or source.get("image") or source.get("video") or source.get("media_id") or "media"
    parts = [str(media)]
    if source.get("region_id"):
        parts.append(str(source["region_id"]))
    if source.get("time_seconds") is not None:
        parts.append(f"t={source['time_seconds']}s")
    return " ".join(parts)


def _measurements(evidence: Any) -> dict[str, Any]:
    if not isinstance(evidence, dict):
        return {}
    return {k: evidence[k] for k in _MEASUREMENT_KEYS if k in evidence and evidence[k] is not None}


def _summarize_observations(rule_number: int, observations: list[dict[str, Any]]) -> str:
    flagged = [o for o in observations if o.get("rule_triggered") is True]
    total = len(observations)
    features = {o.get("feature") for o in observations}

    if "ui_text_contrast" in features:
        ratios = [(o["evidence"]["contrast_ratio"], o) for o in observations
                  if isinstance(o.get("evidence"), dict) and "contrast_ratio" in o["evidence"]]
        text = f"{len(flagged)} of {total} text regions below the 4.5:1 contrast threshold"
        if ratios:
            lowest, obs = min(ratios, key=lambda pair: pair[0])
            text += f" (lowest {lowest:.2f}:1 in {_describe_source(obs.get('source'))})"
        return text
    if "rapid_brightness_transitions" in features:
        peaks = []
        for o in observations:
            ev = o.get("evidence") or {}
            peak = ev.get("max_transitions_in_one_second")
            if peak is not None:
                when = ev.get("peak_time_seconds")
                at = f" at {when}s" if when is not None else ""
                peaks.append(f"{_describe_source(o.get('source'))}: {peak} brightness transitions in one second{at}")
        verdict = "exceeds" if flagged else "within"
        return f"{len(flagged)} of {total} videos flagged ({verdict} screening threshold); " + "; ".join(peaks)
    if "text_height_pixels" in features:
        return f"{len(flagged)} of {total} text regions shorter than the screening text height"
    if "text_readable_at_intended_size" in features:
        return f"{len(flagged)} of {total} reviewed regions marked not readable at intended size"
    if "interface_has_clear_label" in features:
        return f"{len(flagged)} of {total} reviewed interface elements lack a clear label"
    contextual = {"subtitle_availability", "audio_interference", "control_remapping",
                  "rapid_input_requirement", "timing_adjustment"}
    if features & contextual:
        locations = "; ".join(_describe_source(o.get("source")) for o in (flagged or observations)[:MAX_EVIDENCE_ITEMS])
        return f"{len(flagged)} of {total} contextual observations flagged for R{rule_number}: {locations}"
    return f"{len(flagged)} of {total} observations flagged for rule R{rule_number}"


def facts_from_questionnaire(answers: dict[str, Any] | None, memory: WorkingMemory) -> None:
    for field_name in QUESTIONNAIRE_FACTS:
        value = _parse_answer((answers or {}).get(field_name, "unknown"))
        if value is None:
            continue
        memory.assert_fact(field_name, FactSource(
            source=QUESTIONNAIRE_SOURCE, value=value, automated=False,
            summary=f"Questionnaire answer: {'Yes' if value else 'No'}",
        ))


def facts_from_module(output: dict[str, Any], memory: WorkingMemory) -> None:
    """Convert one analysis module's output (e.g. visual_accessibility.analyze_media)."""
    module = str(output.get("module") or "analysis_module")
    grouped: dict[int, list[dict[str, Any]]] = {}
    for obs in output.get("facts", []):
        try:
            rule_number = int(str(obs.get("rule_id")).lstrip("Rr"))
        except (TypeError, ValueError):
            continue
        if rule_number in RULE_NUMBER_TO_FACT and isinstance(obs.get("rule_triggered"), bool):
            grouped.setdefault(rule_number, []).append(obs)

    for rule_number, observations in sorted(grouped.items()):
        flagged = [o for o in observations if o["rule_triggered"]]
        shown = (flagged or observations)[:MAX_EVIDENCE_ITEMS]
        details = [{"where": _describe_source(o.get("source")), "feature": o.get("feature"),
                    "flagged": o["rule_triggered"], "measurements": _measurements(o.get("evidence"))}
                   for o in shown]
        # Repeated OCR hits are grouped into one fact per rule rather than
        # being treated as independent confirmed violations.
        memory.assert_fact(RULE_NUMBER_TO_FACT[rule_number], FactSource(
            source=module, value=bool(flagged),
            automated=not all((o.get("evidence") or {}).get("assessment") == "human supplied"
                              for o in observations),
            summary=f"{module.replace('_', ' ').capitalize()}: {_summarize_observations(rule_number, observations)}",
            details=details,
        ))


# --------------------------------------------------------------------------
# Inference engine
# --------------------------------------------------------------------------

def _matches(condition: Condition, memory: WorkingMemory) -> bool:
    results = (memory.value(c.fact) == c.value for c in condition.clauses)
    return all(results) if condition.combinator == "all" else any(results)


def _assessed(condition: Condition, memory: WorkingMemory) -> bool:
    known = [memory.known(f) for f in condition.facts]
    return all(known) if condition.combinator == "all" else any(known)


class InferenceEngine:
    def __init__(self, knowledge_base: KnowledgeBase | None = None, max_passes: int = 20) -> None:
        self.kb = knowledge_base or KnowledgeBase.from_file()
        self.max_passes = max_passes

    def evaluate(self, questionnaire: dict[str, Any] | None = None,
                 module_outputs: Iterable[dict[str, Any]] = ()) -> dict[str, Any]:
        """Build working memory from all inputs, then run forward chaining."""
        start = time.perf_counter()
        memory = WorkingMemory()
        facts_from_questionnaire(questionnaire, memory)
        warnings: list[str] = []
        for output in module_outputs:
            if not output:
                continue
            facts_from_module(output, memory)
            warnings.extend(str(w) for w in output.get("warnings", []))
            warnings.extend(f"{e.get('filename', 'upload')}: {e.get('message', 'analysis failed')}"
                            for e in output.get("errors", []) if isinstance(e, dict))
        result = self.evaluate_rules(memory)
        result["warnings"] = warnings
        result["media_evidence"] = self._media_evidence(memory, warnings)
        result["execution_time"] = round(time.perf_counter() - start, 4)
        return result

    def evaluate_rules(self, memory: WorkingMemory) -> dict[str, Any]:
        """Forward chaining to a fixpoint (evaluateRules() in the Milestone 2 design)."""
        findings: dict[str, dict[str, Any]] = {}
        fired: set[str] = set()
        combinations: list[dict[str, Any]] = []
        trace: list[dict[str, Any]] = []

        for pass_number in range(1, self.max_passes + 1):
            fired_this_pass = False
            for rule in self.kb.rules:
                if rule.id in fired or not _matches(rule.condition, memory):
                    continue
                fired.add(rule.id)
                fired_this_pass = True
                findings[rule.id] = self._make_finding(rule, memory)
                memory.assert_fact(f"finding:{rule.id}", FactSource(
                    source="inference", value=True, automated=False, summary=f"{rule.id} fired"))
                trace.append({"step": len(trace) + 1, "pass": pass_number, "rule": rule.id,
                              "matched": rule.condition.facts, "action": f"assert finding:{rule.id}"})

            # Combination rules (added in Milestone 3, not in the original design):
            # when related base rules fire together, escalate their severity so
            # the overall result reflects the combined impact on players.
            for combo in self.kb.combination_rules:
                if combo.id in fired or not _matches(combo.condition, memory):
                    continue
                fired.add(combo.id)
                fired_this_pass = True
                for target in combo.escalate_rules:
                    finding = findings[target]
                    if SEVERITY_LEVELS.index(combo.escalate_severity) > SEVERITY_LEVELS.index(finding["severity"]):
                        finding["severity"] = combo.escalate_severity
                    finding["escalated_by"].append(combo.id)
                combinations.append({"id": combo.id, "name": combo.name,
                                     "rules": list(combo.escalate_rules),
                                     "severity": combo.escalate_severity,
                                     "explanation": combo.explanation})
                memory.assert_fact(f"combination:{combo.id}", FactSource(
                    source="inference", value=True, automated=False, summary=f"{combo.id} fired"))
                trace.append({"step": len(trace) + 1, "pass": pass_number, "rule": combo.id,
                              "matched": combo.condition.facts,
                              "action": f"escalate {', '.join(combo.escalate_rules)} to {combo.escalate_severity}"})
            if not fired_this_pass:
                break

        rule_status = []
        for rule in self.kb.rules:
            if rule.id in fired:
                status = "issue_found"
            elif _assessed(rule.condition, memory):
                status = "no_issue_detected"
            else:
                status = "not_assessed"
            basis = sorted({s.source for f in rule.condition.facts if memory.known(f)
                            for s in memory.facts[f].sources})
            rule_status.append({"rule_id": rule.id, "issue": rule.issue, "status": status, "basis": basis})

        ordered = sorted(findings.values(), key=lambda f: (-SEVERITY_LEVELS.index(f["severity"]),
                                                           int(f["rule_id"][1:])))
        unknown = [r["rule_id"] for r in rule_status if r["status"] == "not_assessed"]
        return {
            "findings": ordered,
            "rules_total": len(self.kb.rules),
            "rules_assessed": len(self.kb.rules) - len(unknown),
            "unknown_rules": unknown,
            "total_issues": len(ordered),
            "high_priority": sum(f["severity"] == "High" for f in ordered),
            "rule_status": rule_status,
            "combinations": combinations,
            "inference_trace": trace,
            "knowledge_base_version": self.kb.version,
        }

    @staticmethod
    def _make_finding(rule, memory: WorkingMemory) -> dict[str, Any]:
        sources = [s for name in rule.condition.facts if memory.known(name)
                   for s in memory.facts[name].sources]
        conflict = any(memory.facts[n].conflict for n in rule.condition.facts if memory.known(n))
        automated = any(s.automated for s in sources)
        evidence = "; ".join(s.summary for s in sources)
        if conflict:
            evidence += ". Sources disagree; an expert should confirm this finding."
        return {
            "rule_id": rule.id,
            "issue": rule.issue,
            "category": rule.category,
            "severity": rule.severity,
            "base_severity": rule.severity,
            "recommendation": rule.recommendation,
            "reference": rule.reference,
            "evidence": evidence,
            "evidence_details": [d for s in sources for d in s.details],
            "sources": sorted({s.source for s in sources}),
            "automated": automated,
            "conflict": conflict,
            "review_required": automated or conflict,
            "escalated_by": [],
        }

    @staticmethod
    def _media_evidence(memory: WorkingMemory, warnings: list[str]) -> list[dict[str, str]]:
        cards = []
        for name, fact in memory.facts.items():
            for s in fact.sources:
                if s.source in (QUESTIONNAIRE_SOURCE, "inference"):
                    continue
                rule_id = QUESTIONNAIRE_FACTS.get(name, "")
                cards.append({"source": f"{s.source.replace('_', ' ').title()} ({rule_id})",
                              "description": s.summary.split(": ", 1)[-1]})
        cards.extend({"source": "Analysis warning", "description": w} for w in warnings[:5])
        return cards
