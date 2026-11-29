# Persistent local Studio worker

The previous startup checked a detached PowerShell watcher only once. The API
could accept new paid jobs while the watcher was absent. The process could be
gone with queued jobs left on disk. A stale stage alone never proves a crash.

The new per-workspace Windows Scheduled Task runs under the logged-in user,
independent of the VS Code terminal. A supervisor restarts a child watcher
after it exits and writes a timestamped heartbeat. The watcher acknowledges
readiness only after taking its exclusive lock and recovering interrupted
envelopes. Docker must be available before a queued job is claimed. On restart
the old recovery rules preserve terminal results and fail interrupted running
jobs instead of repeating paid requests. Pending jobs are not discarded.
The API refuses new jobs when the heartbeat is unavailable (enabled in the
local Studio Compose override); Studio polls and displays the worker state.

Start with .\\studio-worker.ps1; inspect with .\\studio-worker.ps1 -Status.
Start-studio also invokes the task setup. Task Scheduler registration may be
restricted by Windows policy. In that case the error is surfaced, not hidden.
A living legacy watcher is not automatically terminated; migrate when idle.
A running scheduled task is not forcibly restarted. The task runs at logon,
not as an always-on server when the user is logged out.

No heartbeat can prove that a paid network request is progressing. A live
busy watcher is not killed or replayed automatically. Windows/Docker execution
and Task Scheduler installation need local integration testing.

An interrupted job with its own result file, a local source ZIP, a built index
and valid technical/visual marker is finalized rather than retried. Other
interrupted jobs are marked failed; terminal records are left unchanged.
The offline Windows smoke test covers these cases using a temporary workspace.

## Test isolation

The local Compose runtime requires a live worker heartbeat. API tests use
private temporary job/output roots and explicitly disable the live-worker
requirement except in dedicated gate tests, which enable it and supply
controlled heartbeat fixtures. CI enables STUDIO_WORKER_REQUIRED=1 to match
the local runtime and catch environment-dependent regressions. The running
application retains the worker gate unchanged; a passing isolated API suite
is not proof of actual Windows/Docker worker connectivity.

## Runtime image refresh

The agent Docker context uses an explicit allowlist. Every new Dockerfile COPY source must be included. CI now builds the actual agent, audit and site-builder images; source-only unit tests do not validate Docker context. Refresh builds both new images under temporary tags before stopping the backend. After a second idle-queue check it stops enqueueing, rechecks pending/running jobs and promotes the images. On a failed promotion it attempts to restore previous tags and restart the existing backend. No volumes are removed. A Windows fixture test covers failed agent/audit staging and failed tag promotion. Real local Docker acceptance is still required.

## Idempotent worker startup

Repeated startup verifies fresh heartbeat, feature acknowledgement, actual
workspace supervisor and watcher command lines, and the child/parent PID
relationship before interpreting the Task Scheduler state. A healthy existing
worker is reused even when the scheduler reports Ready. The final startup
check after an explicit restart is verification-only: it cannot register or
restart the task. The isolated Windows reuse regression covers Ready/Running
scheduler state and rejects a mismatched parent PID or missing feature.
The real local scheduler/worker still requires acceptance on Windows.

Readiness failures now retain the specific last failed check (heartbeat age,
supervisor state, feature mismatch, process identity or parent PID) instead of
reporting only a generic timeout. Verification never kills or registers a task.

## Supervisor recovery without interrupting jobs

A supervisor v2 acquires its exclusive workspace lock before adopting an existing
watcher. It checks the actual process identity, PID acknowledgement, feature and
exclusive watcher lock. The watcher is not killed or duplicated. The new heartbeat
explicitly identifies adoption. Temporary telemetry failures no longer terminate
monitoring. Scheduled task registration adds a repeating activation with IgnoreNew
so a supervisor that exits can be replaced even when Task Scheduler reports Ready.
Existing task registration is updated when normal worker startup registers it again.
The real-process Windows smoke test launches the actual idle watcher, replaces two
supervisors and verifies the unchanged watcher PID. No Docker or AI is used in this test.


## Bounded generation recovery

The generation pipeline retries one recognized transient provider failure (HTTP
408/425/429/5xx, connection failure or request timeout) only when no source
checkpoint exists. The retry uses a fresh output directory; the failed attempt
and its log are preserved. Authentication and infrastructure failures are not
replayed as paid AI requests.

If OpenHands exits after saving a source checkpoint, the pipeline does not
discard completed files or restart art direction. It converts the interrupted
run into a source-stage recovery request and allows one bounded technical
repair. The same shared `docker/studio-agent/technical-checks.json` allowlist
is consumed by PowerShell and Python, preventing the two repair gates from
disagreeing about which audit failures are eligible.

The worker allows at most one technical repair per generation. Visual-quality
repairs remain opt-in, and publication still requires a successful technical
audit. A failed recovery retains every attempt, checkpoint, build log and audit
report; it is never marked complete merely because a preview exists.
