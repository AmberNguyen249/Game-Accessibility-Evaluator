"""Knowledge base and forward-chaining inference engine.

NOTE: This file makes expert_system a Python package so other code (such as the
Flask backend) can import this module's classes directly, e.g.
    from expert_system import InferenceEngine, KnowledgeBase
"""
from .knowledge_base import KnowledgeBase, KnowledgeBaseError, QUESTIONNAIRE_FACTS
from .inference_engine import InferenceEngine, WorkingMemory

__all__ = ["KnowledgeBase", "KnowledgeBaseError", "InferenceEngine", "WorkingMemory",
           "QUESTIONNAIRE_FACTS"]
