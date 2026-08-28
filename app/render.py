"""Human-readable plain-text rendering of the analysis results.

The API and CLI return JSON by default (machine-readable, LLM-friendly). These
renderers produce the simple text summary a support engineer can read at a
glance. Pure functions over the response models — no logic, just formatting.

Emphasis is done with UPPERCASE, underlined headers and blank-line spacing —
the portable "bold" that renders the same in a terminal, in `curl` output, and
in the browser `<pre>` (ANSI/HTML bold would corrupt one of those surfaces).
"""

from __future__ import annotations

from app.models import LogAnalysis, RootCauseReport, TriageResult


def _title(text: str) -> str:
    text = text.upper()
    return f"{text}\n{'=' * len(text)}"


def _section(text: str) -> str:
    text = text.upper()
    return f"{text}\n{'-' * len(text)}"


def to_text(result: object) -> str:
    """Render any of the three result models to plain text."""
    if isinstance(result, LogAnalysis):
        return render_log_analysis(result)
    if isinstance(result, TriageResult):
        return render_triage(result)
    if isinstance(result, RootCauseReport):
        return render_root_cause(result)
    return str(result)


def render_log_analysis(a: LogAnalysis) -> str:
    levels = ", ".join(f"{k}={v}" for k, v in sorted(a.byLevel.items())) or "none"
    blocks = [f"{_title('Log Analysis')}\n{a.totalEntries} entries · {levels}"]

    if a.clusters:
        lines = [_section("Top Error Clusters")]
        for c in a.clusters[:5]:
            lines.append(f"  • [{c.count}x] {c.service} ({c.level.value})")
            lines.append(f"      {c.representativeMessage}")
        blocks.append("\n".join(lines))

    if a.anomalies:
        lines = [_section("Anomalies")]
        for an in a.anomalies:
            lines.append(f"  • {an.description}")
        blocks.append("\n".join(lines))

    blocks.append(f"{_section('Summary')}\n{a.summary}")
    return "\n\n".join(blocks)


def render_triage(t: TriageResult) -> str:
    blocks = [f"{_title('Triage')}\nPriority {t.priorityScore:.0f} ({t.priorityBand})"]

    lines = [_section("Where To Start")]
    lines.append(f"  Check first: {t.suggestedServiceToCheck}")
    lines.append(f"  {t.investigationStartingPoint}")
    blocks.append("\n".join(lines))

    if t.similarIncidents:
        lines = [_section("Similar Past Incidents")]
        for s in t.similarIncidents:
            lines.append(f"  • {s.id} ({s.similarityScore:.2f}) {s.title}")
            lines.append(f"      resolution: {s.resolution}")
        blocks.append("\n".join(lines))

    blocks.append(f"{_section('Reasoning')}\n{t.reasoning}")
    return "\n\n".join(blocks)


def render_root_cause(r: RootCauseReport) -> str:
    top = r.rankedCauses[0] if r.rankedCauses else None
    first = (
        f"ROOT CAUSE — top confidence {top.confidence:.2f} on {top.service}"
        if top else "ROOT CAUSE — no probable cause identified"
    )
    blocks = [f"{first}\n{'=' * len(first)}\n{r.summary}"]

    if r.rankedCauses:
        lines = [_section("Ranked Causes")]
        for c in r.rankedCauses:
            related = f" (related {c.relatedIncidentId})" if c.relatedIncidentId else ""
            lines.append(f"  • [{c.confidence:.2f}] {c.service}: {c.cause}{related}")
            for ev in c.evidence:
                lines.append(f"      - {ev}")
            if c.supportingLogs:
                lines.append("      Supporting Logs")
                lines.append("      " + "-" * len("Supporting Logs"))
                for le in c.supportingLogs:
                    tid = f" [{le.traceId}]" if le.traceId else ""
                    lines.append(
                        f"        {le.timestamp:%H:%M:%S} {le.level.value} "
                        f"{le.service}: {le.message}{tid}"
                    )
        blocks.append("\n".join(lines))
    else:
        blocks.append(f"{_section('Ranked Causes')}\n  No probable cause identified.")

    # Playbook comes last: read the evidence/logs, then run these steps.
    if r.playbook:
        lines = [_section("Playbook To Start")]
        for i, step in enumerate(r.playbook, 1):
            lines.append(f"  {i}. {step}")
        blocks.append("\n".join(lines))

    return "\n\n".join(blocks)
