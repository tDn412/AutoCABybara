# Board Demo: Seven-Day Execution Plan

Assumption: preparation starts Wednesday, 26 August 2026, with the board demonstration on Wednesday, 2 September 2026. Shift the dates while preserving the sequence if the meeting date changes.

## Demo outcome

In 12–15 minutes, demonstrate that the pilot can:

1. Load an explainable infrastructure topology from replaceable source adapters.
2. Analyze one host-reboot CR deterministically.
3. Stop propagation when Payment retains its minimum replicas.
4. Analyze overlapping CRs and expose a larger combined blast radius.
5. Explain every conclusion with a path, rule, replica calculation, and source provenance.
6. Preserve an immutable, replay-safe audit record without changing topology state.
7. Show a credible path from the 20-CR/day pilot to the larger operating model.

The board decision requested at the end should be explicit: approval to run a limited operational pilot with real read-only source adapters and agreed success measures.

## Rules for the week

- Keep the live demo to `REBOOT HOST`; do not add more change types this week.
- Treat reliability, evidence, and clarity as more important than feature count.
- Stop feature development after Day 4.
- Do not use unverified production data in the board demonstration.
- End every day with a passing build and a short written status update.
- Keep a screen recording and static screenshots as the fallback demonstration.

## Current verified baseline — 26 August

These engineering foundations are already complete; the week should convert them into a reliable board demonstration.

- [x] Docker build and startup succeed.
- [x] API and Neo4j containers are healthy.
- [x] 23 automated tests pass.
- [x] CR-001 produces Payment `DEGRADED` and stops correctly.
- [x] Combined CR-001+CR-002 produces Payment and Billing `UNAVAILABLE`.
- [x] CR-003 proves different HA results within one host failure domain.
- [x] Production CR and topology property contracts reject incomplete or unknown data.
- [x] Analysis history is persisted separately from topology and survives API restart.
- [x] Idempotent replay and conflicting-key rejection are verified.
- [x] Request IDs, structured logs, liveness, and readiness are verified.
- [x] Containers run with localhost-only ports; the API runs as a non-root user.
- [ ] Cytoscape.js is available offline.
- [ ] Backup restoration has been rehearsed.
- [ ] Repeatability/latency report has been produced.
- [ ] Board deck, script, Q&A, screenshots, and fallback recording are complete.

## Daily health check

Run this at the beginning and end of every workday:

```bash
cd /home/tu/Documents/AutoCAB/cloud-impact-lab
docker compose up -d --build
docker compose exec cab-impact-api pytest -q
docker compose exec cab-impact-api python scripts/seed_graph.py
curl -fsS http://localhost:8000/api/health/live
curl -fsS http://localhost:8000/api/health/ready
docker compose ps
```

Record failures and their resolution in the daily notes. Do not carry an unexplained failing check into the next day.

---

## Day 1 — Wednesday, 26 August: Freeze scope and board story

Goal: agree on exactly what the prototype proves and what decision the board should make.

### Morning

- [ ] Write the one-sentence problem statement: current change-impact assessment cannot reliably identify infrastructure and service overlap before CAB approval.
- [ ] Write the one-sentence method: combine authoritative topology facts with deterministic, versioned propagation rules.
- [ ] Define the pilot boundary: 20 CRs/day, one CR action, one site, selected services, read-only source integration.
- [ ] Define what is explicitly out of scope: automatic approvals, executing changes, natural-language CR parsing, LLM reasoning, and full cloud coverage.
- [ ] Select the board decision to request: permission, owners, and a time-boxed real-data pilot.

### Afternoon

- [ ] Verify CR-001, CR-001+CR-002, and CR-003 from the UI.
- [ ] Capture the expected affected-entity table for each scenario.
- [ ] Confirm audit history survives an API restart.
- [ ] Confirm topology nodes contain no persisted `impact` property.
- [ ] Create a one-page list of assumptions, limitations, and risks.

### End-of-day gate

- [ ] The story can be explained to a non-technical executive in under two minutes.
- [ ] No proposed demo feature is outside the frozen scope.
- [ ] All automated tests pass.

Deliverables: final scope statement, requested board decision, three expected-result tables.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 2 — Thursday, 27 August: Make the demo self-contained and recoverable

Goal: make the demonstration reliable on the presentation laptop without depending on external services.

### Morning

- [ ] Vendor the pinned Cytoscape.js asset under `app/static/` so the graph works without internet access.
- [ ] Replace the CDN reference with the local static asset.
- [ ] Test the UI with networking disabled after Docker images are available.
- [ ] Verify that all application and Neo4j ports are bound only to localhost.
- [ ] Change the lab Neo4j password used for the board demonstration.

### Afternoon

- [ ] Test a clean reset and idempotent reseed.
- [ ] Write and test a five-minute recovery procedure for a stopped API container.
- [ ] Export a database backup or volume snapshot and verify the restoration procedure on a disposable copy.
- [ ] Capture screenshots of Master Graph, CR-001, combined CR-001+CR-002, and analysis history.
- [ ] Record a short fallback video showing the full workflow.

### End-of-day gate

- [ ] The UI works without internet access.
- [ ] Reset, seed, and recovery can be completed in under five minutes.
- [ ] A fallback video and screenshots are available in two locations.

Deliverables: offline UI, recovery runbook, verified backup, fallback recording.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 3 — Friday, 28 August: Prove correctness and explainability

Goal: make every live result defensible under technical questioning.

### Morning

- [ ] Document the stored direction and propagation direction of every relationship used by the engine.
- [ ] Validate the Payment replica calculation at exactly the minimum boundary.
- [ ] Validate that a degraded Payment service does not affect Billing or Payment's database/cache/queue.
- [ ] Validate the shared-host CR-003 behavior: Payment degraded, Billing unavailable.
- [ ] Validate duplicate-target deduplication and invalid-request rejection.

### Afternoon

- [ ] Prepare a one-page evidence explanation for CR-001.
- [ ] Prepare a one-page evidence explanation for the combined CR-001+CR-002 case.
- [ ] Verify source, source ID, observation time, confidence, schema version, and ingestion-run ID in the UI.
- [ ] Ask one backend/infrastructure reviewer to challenge the rules and dependency directions.
- [ ] Resolve or document every reviewer concern.

### End-of-day gate

- [ ] Every affected entity has a reason, ordered path, and structured evidence.
- [ ] Every unaffected contextual entity has a clear explanation for why propagation stops.
- [ ] A reviewer can reproduce the expected results independently.

Deliverables: evidence sheets, reviewed propagation rules, signed-off scenario matrix.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 4 — Saturday, 29 August: Validate production-pilot operations

Goal: demonstrate that the method is suitable for a controlled 20-CR/day pilot, not only a visual POC.

### Morning

- [ ] Run a small repeatability test using at least 100 analyses across the three scenarios.
- [ ] Record median and p95 API latency, error count, and database growth.
- [ ] Verify idempotent retries return the same analysis ID.
- [ ] Verify key reuse with a different body returns HTTP 409.
- [ ] Verify analysis history remains readable after API restart.

### Afternoon

- [ ] Review structured logs and request IDs for a complete CR transaction.
- [ ] Verify liveness fails only for process failure and readiness reflects Neo4j connectivity.
- [ ] Document retention, backup, restore, authentication/TLS, and monitoring responsibilities for a real pilot.
- [ ] Produce the 20-to-500-CR/day scaling explanation: adapter throughput, batched graph access, API workers, queueing, and Neo4j HA are later scaling controls—not changes to deterministic rules.
- [ ] Freeze code and data contracts at the end of the day.

### End-of-day gate

- [ ] Zero unexplained failures in the repeatability run.
- [ ] p95 analysis time is recorded and acceptable for interactive CAB use; target under two seconds for this dataset.
- [ ] Audit, recovery, security boundary, and scaling responsibilities are documented.
- [ ] Feature freeze is declared.

Deliverables: repeatability report, latency figures, production-pilot control matrix, scaling explanation.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 5 — Sunday, 30 August: Build the executive presentation

Goal: convert the technical proof into a concise decision-oriented story.

### Morning

- [ ] Create a maximum eight-slide board deck using the structure below.
- [ ] Replace engineering jargon with business impact and control language.
- [ ] Include one architecture diagram and one single-versus-combined impact comparison.
- [ ] Include measured results only; label targets and projections clearly.
- [ ] State limitations directly rather than hiding them.

Recommended slide order:

1. Decision requested.
2. Current CAB risk and operational problem.
3. Deterministic method and architecture.
4. Single-CR result and explainability.
5. Combined-CR overlap result.
6. Production-pilot controls and auditability.
7. 20-CR/day pilot scope, measures, and owners.
8. Roadmap to broader coverage and requested next step.

### Afternoon

- [ ] Write a word-for-word opening of no more than 60 seconds.
- [ ] Write transitions into and out of the live demo.
- [ ] Write a 30-second closing and explicit decision request.
- [ ] Limit technical appendix material to backup slides.
- [ ] Run the complete presentation once and record its duration.

### End-of-day gate

- [ ] The primary presentation is no more than eight slides.
- [ ] The complete talk plus demo is 12–15 minutes.
- [ ] The requested decision, pilot owner, duration, and success measures are unambiguous.

Deliverables: board deck draft, speaking script, technical appendix.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 6 — Monday, 31 August: Rehearse and challenge

Goal: remove ambiguity, timing risk, and avoidable demo failure.

### Morning

- [ ] Run one technical rehearsal with questions after every conclusion.
- [ ] Run one executive rehearsal without explaining implementation details unless asked.
- [ ] Ask a reviewer to interrupt, change the order, and request evidence.
- [ ] Record every question that was difficult to answer.
- [ ] Update slides or the appendix only; do not add product features.

### Afternoon

- [ ] Rehearse the fallback path using screenshots and video instead of the live system.
- [ ] Verify the presentation display, resolution, browser zoom, and readable font sizes.
- [ ] Test on battery power and confirm charger/power-adapter availability.
- [ ] Prepare a second local copy of the repository, deck, screenshots, and recording.
- [ ] Prepare the board Q&A sheet below.

Required Q&A topics:

- [ ] How do we know the result is correct?
- [ ] What happens when source data is stale or wrong?
- [ ] Why Neo4j instead of relational joins?
- [ ] Why deterministic rules instead of an LLM?
- [ ] How does this scale from 20 to 500 CRs/day?
- [ ] Who owns and approves propagation rules?
- [ ] How are security, access, audit, and retention handled?
- [ ] What is the cost and duration of the next pilot?
- [ ] What business measures prove value?

### End-of-day gate

- [ ] Two complete rehearsals finish within 15 minutes.
- [ ] Every required Q&A topic has a concise answer and evidence.
- [ ] The fallback demonstration has been rehearsed, not merely prepared.

Deliverables: revised deck, Q&A sheet, timing record, redundant demo package.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Day 7 — Tuesday, 1 September: Final freeze and dress rehearsal

Goal: enter the meeting with a known-good, frozen demonstration package.

### Morning

- [ ] Run the daily health check from a fresh terminal.
- [ ] Verify all three CR scenarios and analysis history one final time.
- [ ] Verify the board deck and demo use the same terminology and numbers.
- [ ] Remove irrelevant browser tabs, terminal output, and desktop notifications.
- [ ] Create the final tagged archive of code, configuration, deck, and evidence.

### Afternoon

- [ ] Perform a dress rehearsal in the actual meeting room or equivalent display setup.
- [ ] Confirm whether internet access is unavailable or unreliable and use the offline configuration regardless.
- [ ] Print or locally save the opening, closing, Q&A sheet, and recovery commands.
- [ ] Stop making changes after the dress rehearsal unless a critical blocker is found.
- [ ] Confirm meeting time, room/link, presentation owner, and who will handle technical questions.

### End-of-day gate

- [ ] Both containers are healthy and the final test suite passes.
- [ ] The live demo and fallback demo are both ready.
- [ ] The final presentation finishes within 15 minutes.
- [ ] No unresolved critical or high-risk blocker remains.

Deliverables: frozen demo build, final deck, final recording, presentation checklist.

Daily notes:

```text
Status: NOT STARTED
Completed:
Blockers:
Decisions:
Evidence/links:
```

---

## Board-demo run of show — Wednesday, 2 September

| Time | Content | Proof |
|---|---|---|
| 0:00–1:00 | Decision requested and CAB problem | One clear business statement |
| 1:00–3:00 | Method and architecture | Typed Master Graph plus deterministic rules |
| 3:00–6:00 | CR-001 live analysis | Payment degrades; propagation stops correctly |
| 6:00–9:00 | CR-001 + CR-002 combined analysis | Payment and Billing become unavailable |
| 9:00–11:00 | Explainability and audit | Evidence path, replica math, provenance, stored finding |
| 11:00–13:00 | Production-pilot boundary | Controls, 20 CRs/day, limitations, scaling path |
| 13:00–15:00 | Decision request and questions | Owner, duration, measures, next milestone |

## Pilot success measures to propose

Use targets until baseline data is available; do not present them as achieved business results.

- 100% of pilot CRs have a structured target, action, owner, window, reason, and rollback plan.
- 100% of findings include an evidence path and rule-set version.
- At least 95% of pilot CRs receive an analysis without manual topology lookup.
- Median analysis time under two seconds for the agreed pilot topology.
- Zero duplicate analysis records for retried idempotent requests.
- Source freshness and contract validation failures are visible before CAB review.
- Every false positive, false negative, and rule disagreement is reviewed and classified.
- At the end of the pilot, compare assessment time and detected overlap against the existing CAB process.

## Final readiness scorecard

Do not present live unless all critical gates are green.

| Gate | Critical? | Status | Evidence |
|---|---:|---|---|
| Test suite passes | Yes | NOT STARTED | Test output |
| CR-001 result correct | Yes | NOT STARTED | Result capture |
| Combined result correct | Yes | NOT STARTED | Result capture |
| Audit survives restart | Yes | NOT STARTED | API/Neo4j query |
| Offline UI works | Yes | NOT STARTED | Offline rehearsal |
| Backup/fallback works | Yes | NOT STARTED | Video/screenshots |
| Presentation ≤15 minutes | Yes | NOT STARTED | Rehearsal timing |
| Board decision is explicit | Yes | NOT STARTED | Slide 1 and closing |
| Q&A sheet complete | No | NOT STARTED | Q&A document |
| Scaling and limitations documented | No | NOT STARTED | Appendix |

## Daily executive status format

Send or record this at the end of each day:

```text
Overall status: GREEN / AMBER / RED
Completed today:
Evidence produced:
Top blocker:
Decision needed:
Tomorrow's critical outcome:
Demo readiness: __%
```
