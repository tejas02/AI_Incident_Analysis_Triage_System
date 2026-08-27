"""In-memory data stores loaded from the Seed_Data/ JSON tree at startup.

`DataStore.from_seed()` is the trust boundary between raw JSON on disk and typed
models: it validates every record via Pydantic and fails loudly (RuntimeError)
on a missing or malformed file rather than silently running with empty data.

`ServiceTopology` answers the dependency questions the analysis needs: what does
a service depend on, what depends on it, and which affected service is the most
likely origin of a cascade.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from app.models import Alert, HistoricalIncident, LogEntry

_INCIDENTS = TypeAdapter(list[HistoricalIncident])
_LOGS = TypeAdapter(list[LogEntry])
_ALERTS = TypeAdapter(list[Alert])


class ServiceTopology:
    """Directed dependency graph: service -> list of services it depends on."""

    def __init__(self, graph: dict[str, list[str]]):
        self._deps = {svc: list(deps) for svc, deps in graph.items()}
        # Precompute the reverse edges once for dependent lookups.
        self._rdeps: dict[str, list[str]] = {svc: [] for svc in self._deps}
        for svc, deps in self._deps.items():
            for d in deps:
                self._rdeps.setdefault(d, []).append(svc)

    def services(self) -> list[str]:
        return list(self._deps)

    def as_dict(self) -> dict[str, list[str]]:
        return {svc: list(deps) for svc, deps in self._deps.items()}

    def dependencies(self, svc: str) -> list[str]:
        return list(self._deps.get(svc, []))

    def dependents(self, svc: str) -> list[str]:
        return list(self._rdeps.get(svc, []))

    def _transitive(self, svc: str, edges: dict[str, list[str]]) -> set[str]:
        # Iterative DFS; `seen` doubles as the result and the cycle guard.
        seen: set[str] = set()
        stack = list(edges.get(svc, []))
        while stack:
            cur = stack.pop()
            if cur in seen:
                continue
            seen.add(cur)
            stack.extend(edges.get(cur, []))
        seen.discard(svc)
        return seen

    def all_dependencies(self, svc: str) -> set[str]:
        return self._transitive(svc, self._deps)

    def all_dependents(self, svc: str) -> set[str]:
        return self._transitive(svc, self._rdeps)

    def depth(self, svc: str) -> int:
        """Longest path (in edges) from `svc` down to a leaf. Cycle-safe."""
        on_path: set[str] = set()

        def walk(s: str) -> int:
            if s in on_path:
                return 0  # break cycles
            deps = self._deps.get(s)
            if not deps:
                return 0
            on_path.add(s)
            best = 1 + max(walk(d) for d in deps)
            on_path.discard(s)
            return best

        return walk(svc)

    def most_depended_upon(self, services: list[str]) -> str | None:
        """Pick the likely cascade origin among `services`.

        The origin is the service the most other affected services transitively
        depend on; ties break toward greater dependency depth, then alphabetically
        for determinism.
        """
        candidates = [s for s in services if s in self._deps]
        if not candidates:
            return None
        chosen = set(services)
        # Most dependents in scope, then greatest depth, then alphabetically first.
        return min(
            candidates,
            key=lambda s: (-len(self.all_dependents(s) & chosen), -self.depth(s), s),
        )


@dataclass
class DataStore:
    topology: ServiceTopology
    historical_incidents: list[HistoricalIncident] = field(default_factory=list)
    log_batches: dict[str, list[LogEntry]] = field(default_factory=dict)
    alert_scenarios: dict[str, list[Alert]] = field(default_factory=dict)

    @classmethod
    def from_seed(cls, seed_dir: str | Path = "Seed_Data") -> "DataStore":
        root = Path(seed_dir)
        topology = ServiceTopology(_load_json(root / "topology.json"))

        incidents: list[HistoricalIncident] = []
        for path in _sorted_json(root / "Incidents"):
            incidents.extend(_validate(_INCIDENTS, path))

        log_batches = {
            path.stem: _validate(_LOGS, path) for path in _sorted_json(root / "Logs")
        }
        alert_scenarios = {
            path.stem: _validate(_ALERTS, path) for path in _sorted_json(root / "Alerts")
        }
        return cls(topology, incidents, log_batches, alert_scenarios)


def _load_json(path: Path):
    if not path.exists():
        raise RuntimeError(f"Seed file missing: {path}")
    try:
        return json.loads(path.read_text())
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Seed file is not valid JSON: {path} ({exc})") from exc


def _sorted_json(directory: Path) -> list[Path]:
    if not directory.is_dir():
        raise RuntimeError(f"Seed directory missing: {directory}")
    # Sorted for deterministic load order (e.g. concatenated incidents).
    return sorted(directory.glob("*.json"))


def _validate(adapter: TypeAdapter, path: Path):
    try:
        return adapter.validate_python(_load_json(path))
    except ValidationError as exc:
        raise RuntimeError(f"Seed file failed validation: {path}\n{exc}") from exc
