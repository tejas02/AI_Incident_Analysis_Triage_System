# Diagrams — AI-Powered Incident Analysis & Triage System

Slide-ready SVGs live beside this file:
`code_flow.svg`, `call_graph.svg`, `confidence_derivation.svg`.
Mermaid source below for tools that auto-render (drop into slides / edit as needed).

## 1. Code logic flow (request → response)

```mermaid
flowchart TD
  Client -->|HTTP / CLI| Adapters[Adapters: api.py / cli.py]
  Adapters --> Engine[DeterministicEngine]
  Engine --> LA[log_analysis.analyze_logs]
  Engine --> TR[triage.triage_incident]
  Engine --> RC[root_cause.suggest_root_causes]
  LA --> Store[(DataStore &larr; Seed_Data/)]
  TR --> Topo[ServiceTopology]
  RC --> Sim[similarity.py]
  TR -.-> Sim
  LA -. timed .-> Obs[observability.stage_timer &rarr; timingsMs]
  TR --> Render[render.py: JSON or text]
  Render --> Resp[Response]
```

## 2. Function call diagram

```mermaid
flowchart TD
  main --> configure_logging
  main --> from_seed[DataStore.from_seed]
  main --> app[create_app / cli.main]
  app --> eng[DeterministicEngine.*]
  eng --> analyze_logs
  eng --> triage_incident
  eng --> suggest_root_causes
  analyze_logs --> _cluster_errors
  analyze_logs --> _detect_spikes
  triage_incident --> rank_incidents
  triage_incident --> priority_band
  triage_incident --> most_depended_upon[topology.most_depended_upon]
  suggest_root_causes -. reuses .-> analyze_logs
  suggest_root_causes -.-> rank_incidents
  suggest_root_causes --> most_depended_upon
  suggest_root_causes --> _rank
  _rank --> _build_playbook
  rank_incidents --> _score_incident
  _score_incident --> sim[tokenize / cosine_tf / jaccard]
```

## 3. Confidence score & Ranked Causes derivation

```mermaid
flowchart TD
  In[Inputs: logs, alerts, incident, topology] --> A["Alerts: 0.40 * min(1,(cv-th)/th)"]
  In --> L["Logs: 0.35 * min(1, cluster/20) + 0.10 if spike"]
  In --> H["History: 0.35 * sim (if sim >= 0.2)"]
  In --> T["Topology: +0.15 to failing origin"]
  A --> S["Per-service sum + evidence + supportingLogs"]
  L --> S
  H --> S
  T --> S
  S --> C["confidence = min(1.0, score)"]
  C --> Sort["sort by confidence desc, name; top 5"]
  Sort --> R["RANKED CAUSES (cause, service, confidence, evidence, supportingLogs, relatedIncidentId)"]
  R --> P["Playbook: start-here steps from top cause"]
```

### Worked example (stale-price scenario)
```
market-data-feed:
  alerts   0.40   (feed_latency_ms 5200 > 1000)
  logs     0.275  (cluster 10 -> 0.175, +0.10 spike)
  history  0.35 * sim
  topology 0.15   (deepest failing service)
  confidence = min(1.0, ~1.0) = 1.00   -> top RANKED CAUSE
```
