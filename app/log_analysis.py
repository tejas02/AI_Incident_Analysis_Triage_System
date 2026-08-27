"""Capability 1 — Log ingestion & analysis.

Groups error logs into clusters by a normalized message template, detects
error-rate spikes over 60-second buckets, and writes a human-readable summary.
Pure and deterministic so a fixed batch always yields the same result.

The message normalization and spike rule here are the shared contract also used
by root-cause analysis (see root_cause.py), so they live in this one module.
"""

from __future__ import annotations

import logging
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from statistics import median

from app.models import Anomaly, ErrorCluster, LogAnalysis, LogEntry, LogLevel
from app.observability import stage_timer
from app.stores import DataStore

logger = logging.getLogger(__name__)

# Higher rank = more severe; used to pick a cluster's headline level.
_LEVEL_RANK = {
    LogLevel.DEBUG: 0,
    LogLevel.INFO: 1,
    LogLevel.WARN: 2,
    LogLevel.ERROR: 3,
    LogLevel.FATAL: 4,
}
_ERROR_LEVELS = {LogLevel.ERROR, LogLevel.FATAL}

# Spike rule: a 60s bucket must have at least this many errors AND be at least
# this multiple of the service's baseline. Both constants are asserted by tests.
_SPIKE_MIN_COUNT = 5
_SPIKE_MULTIPLE = 3
_BUCKET_SECONDS = 60

# Normalization patterns, applied in this order to turn a concrete error message
# into a template so that messages differing only by ids/numbers cluster together.
_TS_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}[t ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:z|[+-]\d{2}:?\d{2})?"
)
_HEX_RE = re.compile(r"\b[0-9a-f]{8,}\b")
_NUM_RE = re.compile(r"\d+")
_QUOTED_RE = re.compile(r"'[^']*'|\"[^\"]*\"")


def normalize_message(message: str) -> str:
    """Collapse a message to a template: lowercase, mask timestamps/ids/numbers."""
    text = message.lower()
    text = _TS_RE.sub("<ts>", text)
    text = _HEX_RE.sub("<id>", text)
    text = _NUM_RE.sub("<n>", text)
    text = _QUOTED_RE.sub("<val>", text)
    return text


def analyze_logs(store: DataStore, entries: list[LogEntry]) -> LogAnalysis:
    timings: dict[str, float] = {}

    with stage_timer("ingest", timings, logger):
        by_level: dict[str, int] = dict(Counter(e.level.value for e in entries))
        ordered = sorted(entries, key=lambda e: e.timestamp)

    with stage_timer("cluster", timings, logger):
        clusters = _cluster_errors(ordered)

    with stage_timer("detect", timings, logger):
        anomalies = _detect_spikes(ordered)

    with stage_timer("summarize", timings, logger):
        summary = _summarize(store, len(entries), by_level, clusters, anomalies)

    return LogAnalysis(
        totalEntries=len(entries),
        byLevel=by_level,
        clusters=clusters,
        anomalies=anomalies,
        summary=summary,
        timingsMs=timings,
    )


def _cluster_errors(entries: list[LogEntry]) -> list[ErrorCluster]:
    groups: dict[tuple[str, str], dict] = {}
    for e in entries:
        if e.level not in _ERROR_LEVELS:
            continue
        pattern = normalize_message(e.message)
        key = (e.service, pattern)
        g = groups.get(key)
        if g is None:
            g = groups[key] = {
                "service": e.service,
                "pattern": pattern,
                "level": e.level,
                "count": 0,
                "first": e.timestamp,
                "last": e.timestamp,
                "traces": [],
                "messages": [],  # (message, timestamp) for representative pick
            }
        g["count"] += 1
        g["messages"].append((e.message, e.timestamp))
        if _LEVEL_RANK[e.level] > _LEVEL_RANK[g["level"]]:
            g["level"] = e.level
        g["first"] = min(g["first"], e.timestamp)
        g["last"] = max(g["last"], e.timestamp)
        if e.traceId and e.traceId not in g["traces"] and len(g["traces"]) < 3:
            g["traces"].append(e.traceId)

    clusters = [
        ErrorCluster(
            service=g["service"],
            pattern=g["pattern"],
            representativeMessage=_representative(g["messages"]),
            level=g["level"],
            count=g["count"],
            firstTimestamp=g["first"],
            lastTimestamp=g["last"],
            sampleTraceIds=g["traces"],
        )
        for g in groups.values()
    ]
    # Biggest clusters first; stable service order breaks ties deterministically.
    clusters.sort(key=lambda c: (-c.count, c.service))
    return clusters


def _representative(messages: list[tuple[str, datetime]]) -> str:
    """Most frequent original message; ties resolved by earliest occurrence."""
    counts = Counter(m for m, _ in messages)
    earliest: dict[str, datetime] = {}
    for m, t in messages:
        if m not in earliest or t < earliest[m]:
            earliest[m] = t
    return min(counts, key=lambda m: (-counts[m], earliest[m]))


def _detect_spikes(entries: list[LogEntry]) -> list[Anomaly]:
    # Per service: bucket -> error count, plus the set of buckets the service was
    # active in (so quiet buckets pull the baseline down).
    per_service: dict[str, dict[int, int]] = defaultdict(lambda: defaultdict(int))
    active: dict[str, set[int]] = defaultdict(set)
    global_counts: dict[int, int] = defaultdict(int)
    global_active: set[int] = set()

    for e in entries:
        b = _bucket(e.timestamp)
        active[e.service].add(b)
        global_active.add(b)
        if e.level in _ERROR_LEVELS:
            per_service[e.service][b] += 1
            global_counts[b] += 1

    anomalies: list[Anomaly] = []
    for svc in sorted(per_service):
        buckets = per_service[svc]
        counts = [buckets.get(b, 0) for b in sorted(active[svc])]
        baseline = float(median(counts)) if counts else 0.0
        spike_buckets = [
            b for b in sorted(active[svc])
            if _is_spike(buckets.get(b, 0), baseline)
        ]
        anomalies.extend(_merge(svc, spike_buckets, buckets, baseline))

    # Global aggregate only adds signal when more than one service erred.
    if len(per_service) > 1:
        counts = [global_counts.get(b, 0) for b in sorted(global_active)]
        baseline = float(median(counts)) if counts else 0.0
        spike_buckets = [
            b for b in sorted(global_active)
            if _is_spike(global_counts.get(b, 0), baseline)
        ]
        anomalies.extend(_merge("*", spike_buckets, global_counts, baseline))

    return anomalies


def _is_spike(count: int, baseline: float) -> bool:
    return count >= _SPIKE_MIN_COUNT and count >= _SPIKE_MULTIPLE * max(baseline, 1)


def _merge(
    service: str, spike_buckets: list[int], counts: dict[int, int], baseline: float
) -> list[Anomaly]:
    """Merge contiguous spiking buckets into single anomaly windows."""
    out: list[Anomaly] = []
    for start, end in _contiguous(spike_buckets):
        window_start = _from_bucket(start)
        window_end = _from_bucket(end + 1)  # exclusive end of the last bucket
        total = sum(counts.get(b, 0) for b in range(start, end + 1))
        out.append(
            Anomaly(
                type="error_spike",
                service=service,
                description=(
                    f"Error spike on {service}: {total} errors between "
                    f"{_hms(window_start)} and {_hms(window_end)} "
                    f"(baseline {baseline}/min)"
                ),
                windowStart=window_start,
                windowEnd=window_end,
                errorCount=total,
                baseline=baseline,
            )
        )
    return out


def _contiguous(buckets: list[int]) -> list[tuple[int, int]]:
    ranges: list[tuple[int, int]] = []
    for b in buckets:
        if ranges and b == ranges[-1][1] + 1:
            ranges[-1] = (ranges[-1][0], b)
        else:
            ranges.append((b, b))
    return ranges


def _summarize(
    store: DataStore,
    total: int,
    by_level: dict[str, int],
    clusters: list[ErrorCluster],
    anomalies: list[Anomaly],
) -> str:
    errors = by_level.get("ERROR", 0) + by_level.get("FATAL", 0)
    parts = [f"Analyzed {total} entries ({errors} errors)."]
    if clusters:
        top = clusters[0]
        parts.append(
            f"Top cluster: '{top.representativeMessage}' on {top.service} ({top.count}x)."
        )
    if anomalies:
        a = anomalies[0]
        parts.append(
            f"Error spike on {a.service} between {_hms(a.windowStart)} and "
            f"{_hms(a.windowEnd)} ({a.errorCount} errors, baseline {a.baseline})."
        )
        if a.service != "*":
            deps = store.topology.dependencies(a.service)
            dependents = store.topology.dependents(a.service)
            if deps:
                parts.append(
                    f"{a.service} depends on {', '.join(deps)}"
                    + (
                        f"; failures may cascade to {', '.join(dependents)}."
                        if dependents
                        else "."
                    )
                )
            elif dependents:
                parts.append(f"Failures in {a.service} may cascade to {', '.join(dependents)}.")
    if not clusters and not anomalies:
        parts.append("No error clusters or spikes detected.")
    return " ".join(parts)


def _bucket(ts: datetime) -> int:
    return int(ts.timestamp() // _BUCKET_SECONDS)


def _from_bucket(bucket: int) -> datetime:
    return datetime.fromtimestamp(bucket * _BUCKET_SECONDS, tz=timezone.utc)


def _hms(ts: datetime) -> str:
    return ts.astimezone(timezone.utc).strftime("%H:%M:%S")

