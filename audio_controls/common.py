"""Shared observation format consumed by the existing inference engine."""
from __future__ import annotations


def observation(rule_id, feature, triggered, source, **evidence):
    return {'rule_id': rule_id, 'feature': feature, 'rule_triggered': triggered,
            'source': source, 'evidence': evidence}


def boolean(value, name):
    """JSON true/false/null only; missing evidence must remain unknown."""
    if value is not None and type(value) is not bool:
        raise ValueError(f'{name} must be true, false, or null.')
    return value


def result(module):
    return {'module': module, 'schema_version': '0.1', 'facts': [],
            'warnings': [], 'errors': [], 'media_evidence': []}
