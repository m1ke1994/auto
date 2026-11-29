# Offline browser audit recovery

The browser auditor records every screenshot attempt, retries timeouts once (30s then up to 45s), and caps total time spent on screenshots at 240s. Capture failures do not interrupt remaining DOM/interaction checks. The report separates functionalPassed and screenshotsComplete. passed requires both, including all 20 expected desktop/mobile images. Artistic quality remains unverified. Infrastructure failures carry errorStage; screenshot failures identify the device/frame. No screenshots or checks are fabricated, and a screenshot failure does not trigger automatic paid technical repair. The visual review scripts reject incomplete audits before billable requests.

Build and test the auditor with:
```powershell
docker build -t tracknode-studio-audit docker/studio-audit
.\studio-audit-existing.ps1 -RunDirectory ".\studio-agent-output\<existing-run>" -Profile cinema
```
The Docker build executes the capture regression tests and validates the main auditor syntax. The new command tests an existing dist without rebuilding the website, opening a credential-bearing agent, or modifying its original source or reports. Every rerun creates a separate audit-recheck-* folder. An incomplete report is not an approved source archive or a visual acceptance. Do not copy a checkpoint into a publishable archive merely to work around self-review.

## Source gate and primary Hero compilation

The approved model's explicit subject takes precedence over marketing words in
the brief (e.g. headphones and sound architecture are a compact product).
Source quality checks compile the primary Hero on a disposable copy before
checking it; the final export uses the same storyboard caption options. The
compiler owns caption timing and markup, while the agent owns the design,
actual content and assets. Structural failures remain failures, with compiler
and source details printed in the job log and surfaced in the final error.
This does not change budgets or allow automatic paid retries.

## Offline recovery before a paid repair

A complete checkpoint can be exported using a network-disabled container and
normal source validation. This is attempted before paid recovery. A partial
checkpoint remains rejected; no checks are skipped. The original source ZIP
is retained. After refreshing the runtime, studio-recover-camera.ps1 can rebuild
an earlier cinema export in a new run directory, replacing only the trusted
camera files. Normal build and browser checks are mandatory. The report now
identifies exact film samples with framing violations, with unchanged limits.

## Transient browser audit recovery

The technical pipeline now runs one additional offline browser audit on the
same build after a missing/unreadable report, screenshot capture failure or
recognized browser timeout/crash. The first report is kept in
quality-report-attempt-1. Normal functional rejections are not silently
retried; final acceptance still requires the regular auditor to pass. The
Windows manual pipeline smoke simulates a screenshot timeout and verifies
that only the second passed report becomes the active candidate.

## Multipage repair eligibility

A complete route audit may now enter the existing one-attempt technical repair
instead of failing immediately on a secondary page. The shared allowlist
also covers tablet layout, captions and about-metrics markup. Python verifies
all planned routes and per-page check consistency before passing bounded route
diagnostics to the agent. A missing/stale manifest or runtime-only failure
still cannot trigger a blind paid repair. All routes are rebuilt and audited
again. The Windows fixture verifies one dispatch and preservation of the
original archive; it does not call an AI provider.
