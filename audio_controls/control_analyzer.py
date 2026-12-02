"""Evaluate human-supplied control configuration, not raw input recordings."""
from __future__ import annotations

from .common import observation, boolean


class ControlAnalyzer:
    def analyze(self, config):
        """Return facts and contextual evidence for essential actions and timing."""
        actions = config.get('actions', [])
        if not isinstance(actions, list) or len(actions) > 100:
            raise ValueError('controls.actions must be a list of at most 100 actions.')
        complete = boolean(config.get('actions_complete'), 'controls.actions_complete')
        timed = boolean(config.get('timed_tasks_present'), 'controls.timed_tasks_present')
        adjustable = boolean(config.get('timing_adjustable'), 'controls.timing_adjustable')
        records, warnings, facts = [], [], []
        for i, action in enumerate(actions):
            if not isinstance(action, dict):
                raise ValueError(f'controls.actions[{i}] must be an object.')
            name = action.get('name')
            if not isinstance(name, str) or not name.strip() or len(name) > 100:
                raise ValueError(f'controls.actions[{i}].name must be 1–100 characters.')
            fields = {key: boolean(action.get(key), f'controls.actions[{i}].{key}')
                      for key in ('essential', 'remappable', 'rapid_presses', 'alternative_input', 'simultaneous_buttons')}
            if fields['essential'] is True and fields['simultaneous_buttons'] is True:
                warnings.append(f'{name}: essential action uses simultaneous buttons; review input complexity (no dedicated rule).')
            records.append({'name': name.strip(), **fields})
        essential = [a for a in records if a['essential'] is True]
        coverage_complete = complete is True and bool(essential) and all(a['essential'] is not None for a in records)
        for rule_id, feature, test in ((5, 'control_remapping', self.check_remapping),
                                       (6, 'rapid_input_requirement', self.check_input_complexity)):
            values = [(a, test(a)) for a in essential]
            # Positive findings need only one known essential action. A negative
            # fact needs complete coverage and all relevant answers known.
            flagged = [(a, v) for a, v in values if v is True]
            selected = flagged or (values if coverage_complete and all(v is False for _, v in values) else [])
            for a, value in selected:
                source = {'media_type': 'configuration', 'filename': 'Control configuration', 'region_id': a['name']}
                facts.append(observation(rule_id, feature, value, source, assessment='human supplied',
                                         remappable=a['remappable'], rapid_presses=a['rapid_presses'],
                                         alternative_input=a['alternative_input']))
        if timed is True and adjustable is not None:
            facts.append(observation(7, 'timing_adjustment', not adjustable,
                                     {'media_type': 'configuration', 'filename': 'Gameplay configuration'},
                                     assessment='human supplied', timed_tasks_present=timed, timing_adjustable=adjustable))
        return facts, warnings

    @staticmethod
    def check_remapping(action):
        return None if action['remappable'] is None else not action['remappable']

    @staticmethod
    def check_input_complexity(action):
        if action['rapid_presses'] is False or action['alternative_input'] is True:
            return False
        if action['rapid_presses'] is True and action['alternative_input'] is False:
            return True
        return None
