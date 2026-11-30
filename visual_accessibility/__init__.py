"""Visual analysis module for the Game Accessibility Evaluator."""

from .analyzer import VisualAnalyzer, contrast_ratio, relative_luminance

from .ocr import analyze_auto_screenshot

__all__ = ["VisualAnalyzer", "contrast_ratio", "relative_luminance", "analyze_auto_screenshot"]
