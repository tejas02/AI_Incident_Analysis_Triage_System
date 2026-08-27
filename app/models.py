"""Typed request/response models and enums (Pydantic v2).

These are the stable contract shared by the API, the CLI, and the engine. Field
names match the seed JSON exactly (camelCase where shown) so seed files validate
directly at load time. No logic lives here.
"""

from __future__ import annotations

import enum
from datetime import datetime

from pydantic import BaseModel, Field


class LogLevel(str, enum.Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARN = "WARN"
    ERROR = "ERROR"
    FATAL = "FATAL"


class Severity(str, enum.Enum):
    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


# --- Inputs -----------------------------------------------------------------


class LogEntry(BaseModel):
    timestamp: datetime
    level: LogLevel
    service: str
    message: str
    traceId: str | None = None


class Alert(BaseModel):
    service: str
    metric: str
    threshold: float
    currentValue: float


class IncidentInput(BaseModel):
    title: str
    description: str
    affectedServices: list[str]
    severity: Severity
    # Optional so the time-of-day priority factor can use the real incident time;
    # falls back to "now" when omitted (see triage.py).
    occurredAt: datetime | None = None


class HistoricalIncident(BaseModel):
    id: str
    title: str
    description: str
    affectedServices: list[str]
    severity: Severity
    rootCause: str
    resolution: str


class RootCauseRequest(BaseModel):
    """Composite body for the root-cause endpoint/CLI command."""

    logs: list[LogEntry]
    alerts: list[Alert]
    incident: IncidentInput


# --- Log analysis outputs ---------------------------------------------------


class ErrorCluster(BaseModel):
    service: str
    pattern: str  # normalized message template the cluster was grouped by
    representativeMessage: str
    level: LogLevel
    count: int
    firstTimestamp: datetime
    lastTimestamp: datetime
    sampleTraceIds: list[str]


class Anomaly(BaseModel):
    type: str  # currently only "error_spike"
    service: str  # "*" for the all-services aggregate
    description: str
    windowStart: datetime
    windowEnd: datetime
    errorCount: int
    baseline: float


class LogAnalysis(BaseModel):
    """Result of log ingestion & analysis: clusters, spike anomalies, and a summary."""

    totalEntries: int
    byLevel: dict[str, int]
    clusters: list[ErrorCluster]
    anomalies: list[Anomaly]
    summary: str = Field(description="Human-readable overview of what appears to be wrong.")
    timingsMs: dict[str, float] = Field(description="Per-stage durations in milliseconds.")


# --- Triage outputs ---------------------------------------------------------


class SimilarIncident(BaseModel):
    id: str
    title: str
    severity: Severity
    rootCause: str
    resolution: str
    affectedServices: list[str]
    similarityScore: float


class TriageResult(BaseModel):
    """Priority, investigation starting point, and similar past incidents."""

    priorityScore: float = Field(description="0-100; higher is more urgent.")
    priorityBand: str = Field(description="LOW | MEDIUM | HIGH | CRITICAL, derived from the score.")
    suggestedServiceToCheck: str
    investigationStartingPoint: str
    similarIncidents: list[SimilarIncident]
    reasoning: str
    timingsMs: dict[str, float] = Field(description="Per-stage durations in milliseconds.")


# --- Root cause outputs -----------------------------------------------------


class RootCauseSuggestion(BaseModel):
    """One probable cause with confidence, cited evidence, and next steps."""

    cause: str
    service: str
    confidence: float = Field(description="0-1 confidence for this cause.")
    evidence: list[str] = Field(description="Specific logs/alerts/history that point to this cause.")
    supportingLogs: list[LogEntry] = Field(
        default_factory=list,
        description="Actual ERROR/FATAL log entries backing this cause.",
    )
    suggestedNextSteps: list[str]
    relatedIncidentId: str | None = None


class RootCauseReport(BaseModel):
    """Ranked probable causes plus a start-here playbook."""

    rankedCauses: list[RootCauseSuggestion]
    summary: str
    playbook: list[str] = Field(
        description="Ordered 'start here' remediation steps for the top-ranked cause."
    )
    timingsMs: dict[str, float] = Field(description="Per-stage durations in milliseconds.")
