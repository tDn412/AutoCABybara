# CR registry consolidation

Task: use CRRepository/autocab.db for the complete local CAB workflow.

Completion criteria:
- CAB Studio and Overview list the same records from CRRepository.
- Folder sync, package import and single-MOP import write only to that registry.
- File manifests, immutable source snapshots, review corrections/decisions,
  simulation history, advisor job references and frozen exports belong to it.
- Re-import is idempotent; changed source creates a new snapshot and invalidates
  earlier analysis. Concurrent corrections reject stale review revisions.
- Existing HTTP routes and response shapes continue to work; invalid/missing
  sources return 400/404 and stale source/review revisions return 409.
- Existing version-1 databases upgrade without deleting records; legacy mock
  databases are backed up and kept outside the active application storage path.
- Tests use temporary databases, cover restart and export isolation, and the
  complete Python suite finishes with zero failures.

Out of scope: GNOC integration, graph fixture registry consolidation, new
production dependencies, frontend redesign and removal of public HTTP APIs.

Pre-change source and SQLite checkpoint:
`/tmp/autocab-registry-20261008-141629` (local, includes mock DB backups).
