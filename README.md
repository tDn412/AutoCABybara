# Cloud Change Impact Lab

A production-shaped pilot for deterministic CR/CAB blast-radius analysis, intentionally sized for roughly 20 CRs per day. Neo4j stores typed topology and dependency facts; a Python rules engine simulates a structured change without mutating source-of-truth infrastructure state. Completed analyses are persisted as separate immutable audit records.

No LLM, GraphRAG, vector database, machine learning, community detection, or unrestricted graph traversal is used.

For the board-demo preparation schedule and daily tracker, see [DEMO_WEEK_PLAN.md](DEMO_WEEK_PLAN.md).

## Architecture

```text
JSON mock adapters                         Structured CR
(future: NetBox/OpenStack/K8s/CMDB)        REBOOT Host
             │                                  │
             ▼                                  ▼
      Neo4j Master Graph             Change Effect Model
             │                                  │
             └──────── GraphRepository ─────────┘
                                │
                                ▼
                 Deterministic propagation engine
                 (typed rules + HA/dependency policy)
                                │
                    ┌───────────┴───────────┐
                    ▼                       ▼
             Explainable JSON       Cytoscape impact overlay
                    │
                    ▼
       ImpactAnalysis / ImpactFinding audit history
```

The impact engine depends only on `GraphRepository`. Neo4j/Cypher is confined to `Neo4jGraphRepository`, schema creation, and seeding. A real NetBox, OpenStack, Kubernetes, CMDB, network, or CR adapter can replace the JSON ingestion path without changing propagation rules. A different graph store can implement the repository interface.

## Graph schema

Topology labels:

```text
Host, VM, ServiceInstance, Service, Database, Cache,
MessageQueue, Team, Rack, Site, CR
```

Audit labels are kept logically separate:

```text
(ImpactAnalysis)-[:HAS_FINDING]->(ImpactFinding)-[:ABOUT]->(Topology entity)
```

Semantic relationships:

```text
(VM)-[:RUNS_ON]->(Host)
(ServiceInstance)-[:RUNS_ON]->(VM)
(Service)-[:HAS_INSTANCE]->(ServiceInstance)
(Service)-[:DEPENDS_ON]->(Service|Database)
(Service)-[:USES]->(Cache|MessageQueue)
(Host)-[:LOCATED_IN]->(Rack)-[:LOCATED_IN]->(Site)
(Service)-[:OWNED_BY]->(Team)
(CR)-[:TARGETS]->(Host)
```

There is intentionally no `RELATED_TO` edge. Nodes use canonical IDs (for example, `host:compute-17`) and carry a versioned, validated production-pilot property contract. Common fields include source identity, observation time, environment, lifecycle and operational status, schema version, and ingestion-run ID. Type-specific fields include host/VM capacity and placement, service HA/SLO/RTO/RPO policy, instance version and health, and datastore replication details.

Relevant edges carry source, observation time, confidence, schema version, discovery method, and ingestion-run ID; dependency edges also carry `dependency_type`.

Uniqueness constraints are created for the canonical `id` property of every primary label.

## Master Graph versus Impact Graph

The Master Graph is the persisted source-of-truth topology. It answers factual questions such as “which VM runs on this host?” and “which service depends on Payment?” It does not claim that all reachable nodes fail.

The Impact Graph is a per-request simulation result. Impact states, reasons, evidence, and paths are calculated in memory and overlaid in the browser. A completed immutable audit copy is stored in `ImpactAnalysis` and `ImpactFinding` nodes, but impact properties are never written onto infrastructure nodes, so one analysis cannot contaminate another.

`GET /api/graph/master` excludes audit nodes and edges. Audit history is available from dedicated endpoints.

## Production-pilot boundary

The pilot preserves controls whose importance does not depend on daily volume:

- strict Pydantic API and topology contracts;
- canonical identity, provenance, freshness, environment, lifecycle, and ingestion metadata;
- deterministic versioned rules with explainable evidence;
- immutable analysis history separate from topology state;
- request fingerprints and `Idempotency-Key` replay protection;
- request correlation through `X-Request-ID`;
- liveness and dependency-aware readiness endpoints;
- bounded combined requests (maximum 20 CRs);
- explicit connection-pool/retry timeouts, non-root API execution, persistent storage, and localhost-only port exposure.

The intentionally small deployment uses one Neo4j Community instance, one API process, synchronous analysis, and mock adapters. At 20 CRs/day, a queue, cluster, and horizontal API scaling would add complexity without improving the proof.

Dependency direction is handled explicitly. The fact `Billing -[:DEPENDS_ON]-> Payment` is stored in its natural direction, but a Payment outage propagates through the incoming edge to Billing. Conversely, Payment going down never propagates outward to `payment-db`; that edge describes how a database failure could affect Payment, not the reverse.

## Start the lab

The checked-in `.env` contains lab-only defaults. All published ports bind to `127.0.0.1`; change the Neo4j password and put authenticated TLS ingress in front of the API before any remote deployment.

```bash
cd cloud-impact-lab
docker compose up -d --build
docker compose ps
```

Seed the graph (safe to run repeatedly):

```bash
docker compose exec cab-impact-api python scripts/seed_graph.py
```

Expected output:

```text
Hosts created
VMs created
ServiceInstances created
Services created
Dependencies created
Graph seed completed
```

The same operations are available over HTTP:

```bash
curl -X POST http://localhost:8000/api/graph/reset
curl -X POST http://localhost:8000/api/graph/seed
curl http://localhost:8000/api/graph/master
```

Seeding validates every mock source record against its resource contract and aborts on missing or malformed production fields.

## URLs

- Impact visualization: <http://localhost:8000/>
- OpenAPI docs: <http://localhost:8000/docs>
- Neo4j Browser: <http://localhost:7474>
- Bolt: `bolt://localhost:7687`

Neo4j Browser login uses the `NEO4J_USER` and `NEO4J_PASSWORD` values in `.env` (`neo4j` / `change-me` by default).

### Step-by-step impact animation

After a single or combined analysis, the Impact Graph automatically plays the deterministic propagation waves in rule order:

```text
Change effect → Host to VM → VM to ServiceInstance
              → Service replica calculation → Hard dependent service
```

The playback bar shows the active rule and its evidence summary. Use **Pause/Play**, **Previous**, **Next**, the step markers, speed selector, or **Show final**. Parallel effects at the same frontier depth are displayed in one wave. Switching to Master Graph pauses playback; Reset View removes only the simulation overlay.

Useful Browser queries:

```cypher
MATCH (n)-[r]->(m)
RETURN n, r, m;
```

```cypher
MATCH (vm:VM)-[:RUNS_ON]->(h:Host {id: 'host:compute-17'})
RETURN vm, h;
```

```cypher
MATCH (dependent:Service)-[r:DEPENDS_ON]->(dependency)
RETURN dependent, r.dependency_type, dependency;
```

## Run CR-001

Use the selector in the web UI or call:

```bash
curl -s http://localhost:8000/api/cr \
  | jq '.[] | select(.id == "CR-001")' \
  | curl -s http://localhost:8000/api/impact/analyze \
      -H 'Content-Type: application/json' \
      -H 'Idempotency-Key: cab-cr-001-v1' \
      -H 'X-Request-ID: operator-session-001' \
      --data-binary @-
```

Expected affected states:

```text
host:compute-17                    UNAVAILABLE
vm:payment-vm-01                  UNAVAILABLE
service-instance:payment-01       UNAVAILABLE
service:payment                    DEGRADED
```

Billing, Payment's database/cache/queue, ownership, and location remain contextual and unaffected.

If the same idempotency key and body are retried, the original analysis is returned with:

```text
Idempotency-Replayed: true
```

Reusing the key with a different payload returns HTTP `409`.

## Run combined CR-001 + CR-002

```bash
curl -s http://localhost:8000/api/cr \
  | jq '{crs: [.[] | select(.id == "CR-001" or .id == "CR-002")]}' \
  | curl -s http://localhost:8000/api/impact/analyze-combined \
      -H 'Content-Type: application/json' \
      -H 'Idempotency-Key: cab-wave-001-002-v1' \
      --data-binary @-
```

Two Payment instances become unavailable. Only one of three remains, below `minimum_available_replicas=2`, so Payment becomes `UNAVAILABLE`. The engine then follows the incoming hard dependency and marks Billing `UNAVAILABLE`.

## Additional CR edge cases

`CR-003` reboots `compute-35`, which hosts both `payment-vm-03` and `billing-vm-01`. Payment loses one of three replicas and is only `DEGRADED`; Billing loses its sole replica and is `UNAVAILABLE`. This demonstrates that one physical failure domain can produce different service states according to each service's HA policy.

```bash
curl -s http://localhost:8000/api/cr \
  | jq '.[] | select(.id == "CR-003")' \
  | curl -s http://localhost:8000/api/impact/analyze \
      -H 'Content-Type: application/json' \
      -H 'Idempotency-Key: cab-cr-003-v1' \
      --data-binary @-
```

Automated edge-case coverage also verifies:

- two different CR IDs targeting the same host do not double-count replica loss;
- a missing target is rejected;
- a `HOST` target declaration cannot point to a VM;
- empty combined analyses and duplicate CR IDs are rejected;
- invalid scheduling windows (`end_time <= start_time`) are rejected;
- the exact minimum-replica boundary remains `DEGRADED`, not `UNAVAILABLE`.

## Propagation rules

The engine uses a multi-source FIFO frontier and only these allowed transitions:

1. `Host UNAVAILABLE` → VMs hosted on it are `UNAVAILABLE`.
2. `VM UNAVAILABLE` → ServiceInstances on it are `UNAVAILABLE`.
3. An unavailable instance triggers a service-wide replica calculation. Some loss with enough remaining replicas is `DEGRADED`; fewer than `minimum_available_replicas` is `UNAVAILABLE`.
4. Only `Service UNAVAILABLE` traverses incoming `DEPENDS_ON` edges, and only when `dependency_type=hard`.

`OWNED_BY`, `LOCATED_IN`, `USES`, and outbound service-to-resource dependencies do not propagate this outage. A degraded dependency also stops propagation in this prototype.

Every affected entity includes a reason, an ordered path from a CR target, and structured rule evidence. Service replica evidence includes total, unavailable IDs and paths, remaining replicas, and the minimum required.

## Analysis audit history

Each completed analysis records its input fingerprint, CR IDs, creation time, request ID, engine version, rule-set version, affected count, findings, paths, and evidence.

```bash
curl 'http://localhost:8000/api/impact/analyses?limit=20'
curl 'http://localhost:8000/api/impact/analyses/ANALYSIS_ID'
```

Inspect the separation in Neo4j Browser:

```cypher
MATCH (a:ImpactAnalysis)-[:HAS_FINDING]->(f:ImpactFinding)-[:ABOUT]->(entity)
RETURN a, f, entity;
```

## Tests

Unit tests use an in-memory `GraphRepository`, proving that the rules are independent of Neo4j:

```bash
docker compose run --rm cab-impact-api pytest -q
```

They cover the single reboot, combined overlap, shared-host failure domains, duplicate targets, invalid CRs, wrong-direction dependency protection, context-edge protection, change effects, and evidence paths.

For end-to-end health checks after startup:

```bash
curl http://localhost:8000/api/health/live
curl http://localhost:8000/api/health/ready
docker compose logs --no-color cab-impact-api neo4j
```

Every HTTP response includes `X-Request-ID`. If the caller supplies that header, the value is preserved through logs and the stored analysis.

## Reset and stop

The UI's **Reset View** clears only the ephemeral impact overlay. To delete persisted graph nodes:

```bash
docker compose exec cab-impact-api python scripts/reset_graph.py
```

Stop containers while retaining Neo4j data:

```bash
docker compose down
```

Remove containers and the lab volumes only when the persisted graph is no longer needed:

```bash
docker compose down -v
```

## Multi-change engine

The engine now exposes an action catalog via `GET /api/change-types`. Actions are
validated by target-specific handlers and report `SUPPORTED`, `PARTIAL`, or
`PLANNED`; unsupported or incomplete input is never treated as safe. Results
include analysis status, effects, evidence, stop conditions, and timeline steps.

Examples covered by the catalog include host drain/patch, VM restart/migrate,
rolling deploy and scaling, database failover/schema changes, cache and queue
operations, load-balancer target drain, route/firewall changes, DNS, IAM,
secret rotation, configuration, and feature flags. The first six scenarios are
the demo gate; the remaining actions deliberately expose partial capability
until their adapter data is present.

Use the deterministic scheduler and midnight batch worker with:

```bash
curl -X POST http://localhost:8000/api/schedules/preview -H 'content-type: application/json' -d '{"changes":[],"window_start":"2026-08-28T00:00:00+07:00"}'
curl -X POST http://localhost:8000/api/batches/run -H 'content-type: application/json' -d '{"batch_date":"2026-08-28","dry_run":true}'
python scripts/continuous_generator.py --count 20 --actions REBOOT,DRAIN,MIGRATE,ROLLING_DEPLOY,FAILOVER
```

The generator persists CRs only through `POST /api/cr`; Neo4j is the source of
truth and JSON files are seed inputs. Cytoscape.js is pinned locally at
`app/static/vendor/cytoscape.min.js`, so the dashboard also works with network
access disabled. For large topologies the UI should render the affected
subgraph returned by the analysis rather than the complete graph.
