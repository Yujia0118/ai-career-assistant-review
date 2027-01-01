from typing import Protocol

from .models import AnalysisInput, AnalysisResult


class AnalysisError(Exception):
    """The service could not supply an analysis for this input."""


class AIService[Input = AnalysisInput, Result = AnalysisResult](Protocol):
    def analyze(self, data: Input) -> Result:
        """Return a candidate analysis or raise AnalysisError."""
        ...
