---
name: wk-init
description: Run the wk.init lifecycle facade to initialize a repository's Workspace structure and define its architecture, technology stack, tools, storage, secrets, infrastructure, CI/CD, and project structure. Invoke explicitly when the user requests workspace init or fresh adoption.
metadata:
  skm-version: "0.1.1"
  skm-source-repository: "https://github.com/skills-yaml/workspace.git"
  skm-source-revision: "7166112bfa2479bf8897d2137564e88cc3879068"
  skm-source-path: "workspace/instructions/skills/wk-init"
  skm-source-integrity: "sha256:b392f71024a37f85770dea732d188e506d4cf9ffe1ac8f18f9979b66b2f605ef"
  workspace-toolkit-version: "0.21.0"
  workspace-docs-compatibility: "11.x"
  minimum-skm-version: "0.10.0"
  skm-adapter-compatibility: "2.x"
  skm-dependencies: "workspace/adopt-workspace-structure@0.15.1"
---

# wk.init

Route the request through `adopt-workspace-structure` in initialization /
fresh-adoption mode.

1. Require the focused dependency (`adopt-workspace-structure`) and stop with an
   actionable installation or compatibility error when it is unavailable.
2. Inspect the repository for an existing Workspace structure. Use
   fresh-adoption / initialization mode only when none exists; otherwise report
   the detected state and confirm upgrade, repair, or no change with the user
   before any writes. Skill invocation by itself grants no write authority.
3. Let the focused workflow run bounded read-only discovery, then interview the
   user using its architecture and technology definition guide — covering goals,
   task manager (e.g., Go Task or user-preferred alternative), backend/frontend
   stack, storage (SQL/PostgreSQL, NoSQL, block/object store), secrets
   management, infrastructure, CI/CD, and project structure — suggesting best-fit tools
   and waiting for answers before dependent writes.
4. Stop before governed instruction writes unless the human request explicitly
   authorizes the named initialization or adoption scope.
5. Report the adopted version, confirmed architecture/stack decisions,
   validation evidence, unresolved compatibility gaps, and next lifecycle step.

Do not reproduce or weaken the focused skill's migration and safety rules.

## Pinned Workflow Routing

Resolve the concrete target standard through the focused skill. For v7 and
later, include blocked metadata and main-based completion in the migration map;
preserve historical done specs and older pinned contracts. Governed migration
changes require independent review before the pinned final verification.

## Pinned SDLC Contract

Read the repository's pinned SDLC; this skill does not override its authority
or this skill's applicable mode and authority boundaries. Deliver the requested
scope using existing patterns. Report optional improvements separately and leave
them unimplemented. Before substantial scope expansion, identify the concrete
blocker, propose the smallest solution and obtain approval. Standing workflow
authority never grants unrelated work or governed instruction changes.

For v7 and later, ordinary task branches and safe delivery follow task authority.
Done means verified main merge with acceptance, documentation, catalog, versions
and memory reconciled; publication is separate. Preserve done history with
linked follow-ups. Blocked work records previous stage, kind, reason and resume
condition; resume that stage with renewed evidence. Shared test integration is
the default; a documented direct route preserves the same gates.

Security, data integrity, public interfaces, governed instructions and release
controls require independent exact-candidate review. Other non-trivial changes
require it except small low-risk changes with focused tests. Resolve findings
by a fix or reviewer-agreed documented rejection; optional suggestions remain
outside scope. Finish relevant review, fixes, artifacts and knowable records
before final verification. Later edits renew affected evidence. Verify actual
combined integration/main revisions, record acceptance evidence and preserve
host protections; missing coverage/tools are gaps, never a pass.

Use the verification contract for the actual pin:

- v9 and later: changed behavior and all affected direct/transitive consumers
  locally; every required affected CI job on the stable candidate. Docs/spec,
  backend and frontend changes skip unrelated jobs. Preserve required status
  names, validated selection and dependency stages. No blanket full-repository
  run.
- v8: the same affected local boundary, then complete required gates in CI.
  Neither v8 nor any later pin requires a duplicate full local run before CI.
  Missing CI cannot establish final acceptance; unknown impact needs
  investigation and justified CI fallback.
- v7: affected modules during iteration, then full required final-candidate
  checks/tests after review and fixes. Earlier pins retain their own contract.

During development and review fixes, pass changed-component checks before
consumer checks in dependency order. Include interfaces, errors, security,
timing, side effects, configuration, dependencies and generated outputs in
impact analysis. Failures block dependent stages; deduplicate checks, assess
old/new relationships for moves/deletions and group cycles. Reuse only
proven-fresh evidence. Apply these checks only within the authorized mode and
scope. Work on one active task per agent. Split oversized specs into bounded
ordered steps with prerequisites, acceptance mapping and focused validation; use
linked child specs for independently deliverable work and preserve overall
acceptance.

For v11 and later, follow the pinned SDLC's Unfinished Work Notice: if the task
ends before its requested outcome is fully delivered, start the final hand-off
with `**Not finished:**` and one plain sentence naming what is not done. Then
state what was done so far, why it stopped in everyday words, numbered possible
fixes saying who must act with one recommended, and where the work is
preserved. The notice is the only text allowed before a fixed report template,
which still follows in full. A report that delivers its findings is finished
even when they show failures. Explain any error or internal term, never
present partial work as complete, and relay unfinished subagent or peer
hand-offs the same way.
