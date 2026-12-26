# Prompts

Every prompt given to the AI across both omp sessions for this project, grouped by
intent and numbered within each section. Rebuilt from the session transcripts under
`~/.omp/agent/sessions/-AI_Incident_Analysis_Triage_System/`. Consecutive identical
messages are collapsed with a `(×N)` count; system-injected messages (plan banners,
todo nudges, the ponytail reminder) are excluded — they are not user prompts.

Sessions: **S1** `01a03e1c` (init) · **S2** `01a03e3f` (build & iterate).

---

## Setup & Agent Init

1. "Use parallel `task` research agents (core src, tests, configs/build, scripts/docs) and synthesize the findings into one `AGENTS.md` (Repository Guidelines)." *(S1)*
2. "Create a `CLAUDE.md` and pull the relevant pieces from challenge.md: use Python, run with a single command, commented/modular walkable code, no AI calls (train from seed data), log each step, performance profiling, realistic high-volume trading seed data." *(S1)*
3. "omp update" *(S2)*
4. "Create a `seed_data_gen` agent — a `.md` under the agents dir with clear instructions to generate seed data (log batches, historical incidents, service topology) sourced from challenge.md." *(S2)*
5. "Create it at a path where omp can use it." *(S2)*
6. "Spin a `utility_checker` agent under omp's path that takes the requirements doc and audits completeness — functionality/parity only, read-only." *(S2)*
7. "Make `utility_checker` generic — accept any `.md`, report which requirements are complete/partial/missing, and highlight future-phase features." *(S2)*

## Planning Prompts

1. "We want to implement the project as described in challenge.md — give me a step-by-step plan to implementation."
2. "I don't want overcomplicated code; keep it easy to understand, and also produce a document explaining all parts of the code and the tools used."
3. "Seed data should be generated before we do anything, in a folder structure `Seed_Data` with subfolders `Incidents`, `Logs`, `Alerts`."

## Environment & Troubleshooting

1. "use python3.12 instead of python"
2. *(pasted terminal)* "python3.12 runs; `which python3.12` → `/usr/local/bin/python3.12`"
3. "no, don't target python3.12 in our local environment — alias `python3` and run; different people have different setups, requiring a specific version isn't a good idea."
4. *(pasted)* "`pip install -r requirements.txt` → `/usr/local/bin/pip: /usr/bin/python: bad interpreter`; `which pip`"
5. *(pasted)* "fixed the shebang with `sed` → `pip install` now fails `ModuleNotFoundError: No module named 'pkg_resources'`"
6. "help me resolve issues when I try and run the utility from the folder"
7. *(pasted)* "`pip install` still fails with the `pkg_resources` traceback"


## Feature Prompts

1. "Build a lightweight UI to accept input for `POST /logs/analyze`, `/incidents/triage`, `/root-cause` and show results in the browser — simple, not too complicated."
2. "Add an expand/dropdown to each POST panel so the page looks tidy, give it good colors, and confirm each box is tested against random/special-character/blank inputs."
3. "Requirements need LLM pluggability (endpoints already return JSON) — also add a human-readable text format alongside JSON, and have `/root-cause` return a start-here playbook. Then run a minimality pass."
4. "I still can't see the changes in the UI — all endpoints output only JSON, no human-readable text. What did you change?"
5. "While making an API call, can we say whether we want text vs JSON output?" *(→ `?format=text` / `Accept: text/plain`)*
6. "The `/docs` endpoint should include all the new information and explain the JSON-vs-text use case."
7. "`/root-cause` isn't pointing to the logs that support the hypothesis — explicitly call out the supporting logs, then give the playbook."
8. "In `/root-cause`, put the confidence score clearly on the first line, and give the supporting logs an underlined sub-header like RANKED CAUSES."
9. "Make the important steps in the text output bold and more readable with spacing."

## Seed Data Improvements

1. "If a new incident is added to the seed data, how do we make sure the model is trained on it?" *(→ deterministic retrieval; reload, no training)*
2. "I brainstormed more incident scenarios — review which are worth adding, and what's the impact of adding new `*.json` to the seed data."
3. "Add the 8 recommended incidents with corresponding Logs/Alerts and test-suite changes."
4. "Here's a real production log sample (`~/Downloads/tradeweb_example_log.json`) — incorporate some fields/mock data into the seed so it looks realistic, without editing code or changing the workflow." *(Note: this sample was mock data, not a real log.)*
5. "Are there other seed logs we can enrich the same way, without editing code or affecting the workflow?"
6. "Add `id/firedAt/priority/runbookUrl/status` to Alerts (status = `firing`) and `detectedAt/ticket/owner/mttrMinutes` to Incidents."

## Testing Scenarios & Verification Prompts

1. "Fix this pytest failure — running `pytest -q` errors with `ImportError` / `ModuleNotFoundError: fastapi`." *(wrong interpreter / venv)*
2. "I installed the repo on a fresh machine and tests fail with `ModuleNotFoundError: No module named 'fastapi'`." *(diagnose venv/interpreter)*
3. "How many playbooks do we have, and confirm `/root-cause` returns ranked causes with a confidence score, supporting evidence, and suggested next steps."
4. "Are the app logs saved, and do we have enough data for performance profiling?"
5. "Run `curl -s -X POST localhost:8000/logs/analyze -H 'content-type: application/json' -d @Seed_Data/Logs/error_spike.json` 5 times." *(×17 — manual determinism check)*
6. "stop the loop" *(×27)* / "stop" *(×17)* *(halting the manual curl loop)*

## Docs & Visualization Prompts

1. "Go through all omp sessions used to create this utility and save the prompts, responses, and plan-mode changes to a file."
2. "Draw slide-worthy diagrams: code logic flow, function call graph, and a separate diagram for the confidence-score & RANKED CAUSES derivation."
3. "What do the background colors of the different blocks represent?" *(→ added legends)*
4. "This (observability / stage timing) isn't reflected in `docs/diagrams/confidence_derivation.svg`."
5. "Undo that change — it belongs in `code_flow.svg`; go through `code_flow.svg` once more for accuracy."
6. "In `code_flow.svg`, why is there no dotted line from triage and root-cause to the seed data?"
7. "Look at the affected services in the seed incidents and plot the Jaccard matrix to visualize the clusters."
8.  "Also plot the cosine similarities (as implemented) to visualize the seed incidents."
9.  "Create a clear `README.md` (title, description, table of contents, installation/getting-started) explaining what it is and how to run it via CLI and the app URL, preferably with a venv."
10. "Add a `git clone` step to Step 1, and add a CLI example for reaching the root-cause endpoint."
11. "Make the README follow the exact `pip install -r requirements.txt && python main.py` and tell users to use a venv (propose the changes, don't commit)."

## Session & Housekeeping

1. "Make sure all prompts given from the start of this session are saved in `PROMPTS.md`."
2. "I want to connect to an older omp session I was working on since yesterday — it had all the change history and the SVG work as the last endpoint."
3. "omp --resume 01a03e3f"
4. "Find all prompts run across this session and the other session and make sure they aren't already missing from `PROMPTS.md`."
5. "Number and properly format `PROMPTS.md` with sections and correct labelling."
