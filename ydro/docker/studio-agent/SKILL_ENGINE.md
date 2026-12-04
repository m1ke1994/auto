# TrackNode Skill Engine 1.0

Curated, versioned registry in skill_engine.py. The runner selects only relevant
rules before its existing OpenHands conversation. The pinned SDK 1.63.1 receives
them as native always-active Skill objects in AgentContext. The user brief and
existing hard contracts are unchanged. No extra LLM call, public marketplace,
persistent agent memory, terminal, or new tool is enabled.

Generation selects design, quality, security, responsive and performance rules;
cinema adds subject-specific direction; realistic photo workflows add photo rules.
Technical repairs use allowlisted check IDs in compact diagnostics. Visual/photo
repairs preserve the approved design instead of replaying generation instructions.

Each run records skill-selection.json and STUDIO_SKILLS_ACTIVE (IDs, context
length, digest, mode, known check IDs; no brief, credentials or raw diagnostics).
The budget is 3600 characters of skill names/content (not SDK prompt wrapper).
This is an added bounded context, not a measured token or latency reduction.

Registry entries record fix references or explicit design policies. To learn a
new rule: reproduce a defect, distinguish generator/source from runtime/audit,
fix the owner, add a regression test, verify a real project when possible, and
commit the reviewed rule with evidence. Do not promote unverified agent claims
or raw logs automatically. The agent cannot modify the registry through SiteFile.
Public extension workflows were reviewed for design/review principles, not
installed wholesale: their shell, GitHub and memory-write operations do not fit
the isolated site generator. Keep external skill loading disabled.

Offline tests: python -m unittest -v test_skill_engine test_runner
Dockerfile runs both and runner.py --check with selected native skills.
