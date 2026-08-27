"""The analysis engine interface — the one swappable seam in the system.

`AnalysisEngine` is the contract the API and CLI depend on. `DeterministicEngine`
is the shipped implementation: it holds the in-memory `DataStore` and delegates
each capability to a small pure function. To use a real LLM later, implement
`LlmEngine(AnalysisEngine)` with the same three methods and swap the single
instance constructed in `main.py`; the response models are the stable contract,
so nothing else changes.
"""

from __future__ import annotations

import abc

from app.log_analysis import analyze_logs
from app.models import (
    Alert,
    IncidentInput,
    LogAnalysis,
    LogEntry,
    RootCauseReport,
    TriageResult,
)
from app.root_cause import suggest_root_causes
from app.stores import DataStore
from app.triage import triage_incident


class AnalysisEngine(abc.ABC):
    @abc.abstractmethod
    def analyze_logs(self, entries: list[LogEntry]) -> LogAnalysis: ...

    @abc.abstractmethod
    def triage_incident(self, incident: IncidentInput) -> TriageResult: ...

    @abc.abstractmethod
    def suggest_root_causes(
        self, logs: list[LogEntry], alerts: list[Alert], incident: IncidentInput
    ) -> RootCauseReport: ...


class DeterministicEngine(AnalysisEngine):
    """Deterministic, stdlib-only implementation backed by the seed data."""

    def __init__(self, store: DataStore):
        self.store = store

    def analyze_logs(self, entries: list[LogEntry]) -> LogAnalysis:
        return analyze_logs(self.store, entries)

    def triage_incident(self, incident: IncidentInput) -> TriageResult:
        return triage_incident(self.store, incident)

    def suggest_root_causes(
        self, logs: list[LogEntry], alerts: list[Alert], incident: IncidentInput
    ) -> RootCauseReport:
        return suggest_root_causes(self.store, logs, alerts, incident)
