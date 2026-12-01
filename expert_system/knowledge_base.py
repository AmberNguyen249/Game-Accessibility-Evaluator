"""Knowledge base: loads and validates the expert-defined accessibility rules.

Rules live in rules.json so domain experts can edit thresholds, severities,
and recommendations without touching the inference code.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_RULES_PATH = Path(__file__).with_name("rules.json")
SEVERITY_LEVELS = ("Low", "Medium", "High")

# Questionnaire field name (frontend <select name=...>) -> fact name used by rules.
# The fact names deliberately match the frontend question ids.
QUESTIONNAIRE_FACTS = {
    "low_contrast": "R1",
    "unreadable_text": "R2",
    "missing_subtitles": "R3",
    "excessive_flashing": "R4",
    "fixed_controls": "R5",
    "rapid_button_presses": "R6",
    "fixed_time_limits": "R7",
    "unclear_labels": "R8",
    "audio_interference": "R9",
    "short_instruction_duration": "R10",
}

# Analysis modules report numeric rule ids (e.g. 1 for R1); map them to facts.
RULE_NUMBER_TO_FACT = {int(rule[1:]): fact for fact, rule in QUESTIONNAIRE_FACTS.items()}


@dataclass(frozen=True)
class Clause:
    """One condition test: working-memory fact `fact` must equal `value`."""
    fact: str
    value: bool


@dataclass(frozen=True)
class Condition:
    combinator: str  # "all" or "any"
    clauses: tuple[Clause, ...]

    @property
    def facts(self) -> list[str]:
        return [c.fact for c in self.clauses]


@dataclass(frozen=True)
class Rule:
    """A base IF-THEN rule. Firing it asserts the fact `finding:<id>`."""
    id: str
    issue: str
    category: str
    condition: Condition
    severity: str
    recommendation: str
    reference: str = ""


@dataclass(frozen=True)
class CombinationRule:
    """A rule that chains on earlier conclusions and escalates their severity.

    Added in Milestone 3 (not part of the Milestone 2 rule table): when certain
    base rules are triggered together, the combined barrier is more severe than
    each issue alone, so the affected findings are raised to a higher severity.
    """
    id: str
    name: str
    condition: Condition
    escalate_rules: tuple[str, ...]
    escalate_severity: str
    explanation: str = ""


class KnowledgeBaseError(ValueError):
    pass


@dataclass
class KnowledgeBase:
    rules: list[Rule] = field(default_factory=list)
    combination_rules: list[CombinationRule] = field(default_factory=list)
    version: str = ""

    @classmethod
    def from_file(cls, path: str | Path = DEFAULT_RULES_PATH) -> "KnowledgeBase":
        kb = cls()
        kb.load_rules(path)
        return kb

    def load_rules(self, path: str | Path = DEFAULT_RULES_PATH) -> None:
        """Load and validate rules from JSON (loadRules() in the Milestone 2 design)."""
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        self.load_dict(data)

    def load_dict(self, data: dict[str, Any]) -> None:
        self.version = str(data.get("version", ""))
        self.rules = [self._parse_rule(r) for r in data.get("rules", [])]
        known = {r.id for r in self.rules}
        if len(known) != len(self.rules):
            raise KnowledgeBaseError("Duplicate rule ids in knowledge base")
        self.combination_rules = [self._parse_combination(c, known)
                                  for c in data.get("combination_rules", [])]

    def get_rule(self, rule_id: str) -> Rule:
        for rule in self.rules:
            if rule.id == rule_id:
                return rule
        raise KeyError(rule_id)

    # ---- parsing helpers -------------------------------------------------

    @staticmethod
    def _parse_condition(raw: dict[str, Any], owner: str) -> Condition:
        if not isinstance(raw, dict) or len(raw) != 1:
            raise KnowledgeBaseError(f"{owner}: condition must have exactly one of 'all' or 'any'")
        combinator, clauses = next(iter(raw.items()))
        if combinator not in ("all", "any") or not clauses:
            raise KnowledgeBaseError(f"{owner}: condition must be a non-empty 'all' or 'any' list")
        parsed = []
        for clause in clauses:
            if "fact" not in clause or not isinstance(clause.get("is"), bool):
                raise KnowledgeBaseError(f"{owner}: each clause needs 'fact' and boolean 'is'")
            parsed.append(Clause(str(clause["fact"]), clause["is"]))
        return Condition(combinator, tuple(parsed))

    @classmethod
    def _parse_rule(cls, raw: dict[str, Any]) -> Rule:
        rule_id = raw.get("id", "<missing id>")
        for key in ("id", "issue", "category", "condition", "severity", "recommendation"):
            if key not in raw:
                raise KnowledgeBaseError(f"Rule {rule_id}: missing '{key}'")
        if raw["severity"] not in SEVERITY_LEVELS:
            raise KnowledgeBaseError(f"Rule {rule_id}: severity must be one of {SEVERITY_LEVELS}")
        return Rule(
            id=raw["id"], issue=raw["issue"], category=raw["category"],
            condition=cls._parse_condition(raw["condition"], rule_id),
            severity=raw["severity"], recommendation=raw["recommendation"],
            reference=raw.get("reference", ""),
        )

    @classmethod
    def _parse_combination(cls, raw: dict[str, Any], known: set[str]) -> CombinationRule:
        rule_id = raw.get("id", "<missing id>")
        esc = raw.get("escalate") or {}
        targets = tuple(esc.get("rules", ()))
        if not targets or any(t not in known for t in targets):
            raise KnowledgeBaseError(f"Combination rule {rule_id}: escalate.rules must name known rules")
        if esc.get("severity") not in SEVERITY_LEVELS:
            raise KnowledgeBaseError(f"Combination rule {rule_id}: invalid escalate.severity")
        return CombinationRule(
            id=rule_id, name=raw.get("name", rule_id),
            condition=cls._parse_condition(raw.get("condition"), rule_id),
            escalate_rules=targets, escalate_severity=esc["severity"],
            explanation=raw.get("explanation", ""),
        )
