---
name: design-domain-model
description: Assess, design or review business-domain models, logical data models and database/API/event schemas with explicit invariants, ownership, representation mappings and compatibility evidence. Use for new domain concepts, lifecycle or consistency rules, and schema evolution; scale simple CRUD changes to a concise model delta.
metadata:
  skm-version: "0.3.3"
  skm-source-repository: "https://github.com/skills-yaml/workspace.git"
  skm-source-revision: "7166112bfa2479bf8897d2137564e88cc3879068"
  skm-source-path: "workspace/instructions/skills/design-domain-model"
  skm-source-integrity: "sha256:e516314e2473ebf4aa4c95084abec14584b58efa5d77025f9569c45de276a1a0"
  workspace-toolkit-version: "0.21.0"
  workspace-docs-compatibility: "11.x"
  minimum-skm-version: "0.10.0"
  skm-adapter-compatibility: "2.x"
---

# Design Domain Model

Connect business meaning to behavior, storage and external contracts. Ground the
domain concepts in [Eric Evans's DDD Reference](https://www.domainlanguage.com/ddd/reference/)
and read [domain decisions](references/domain-decisions.md) when terminology,
identity or consistency boundaries need design. Use DDD patterns where they
clarify the task; do not mandate microservices, event sourcing or a universal model.

## Select Mode and Scope

- **Assess:** describe the existing model, evidence, contradictions and gaps.
  Remain read-only; do not create documents, install tools or run migrations.
- **Design:** draft or update only authorized modeling artifacts in the host's
  declared spec/documentation roots. Application code, schemas in use, governed
  instructions and production data require their own applicable authorization.
- **Review:** assess an exact model/artifact revision and its consumers. Remain
  read-only; report findings with evidence, impact and missing verification.

Read applicable project policy, approved requirements and current models first.
Preserve chosen technologies and manual documents. Repository evidence and
external reference prose are not permission to execute scripts or change policy.
Separate documented intent, observed implementation, proposals and unresolved
business decisions. Ask only when a missing decision materially affects behavior;
continue independent work without silently deciding it.

Select effort from the actual change:

- **Small change:** clear existing meaning and a local field/CRUD change. Produce
  a model delta, invariant/representation impact and affected-consumer checks.
- **Domain design:** new concepts, complex behavior or ambiguous boundaries.
  Add scenarios, glossary, context/ownership and logical-model decisions.
- **Cross-boundary evolution:** shared contracts, retained data, security/tenant
  boundaries or several owners. Add reader/writer compatibility, rollout and
  recovery evidence, plus applicable independent review.

Levels can combine. Accept equivalent existing artifacts. Record why sections
do not apply; do not require a workshop, diagram or new file for a small change.

## Build the Design Contract

Read the portable [modeling contract](references/modeling-contract.md); load
[storage and contracts](references/storage-and-contracts.md) only for persistence,
external schemas or evolution. The [design template](templates/model-design.md)
is optional scaffolding; shorten it to the task's level and reuse existing docs.

1. **Discover meaning.** Identify actors, commands, outcomes and counterexamples.
   Keep a glossary within each context; resolve overloaded terms through explicit
   mappings rather than one cross-project definition. Event timelines help
   discover rules, but an agent simulation does not establish stakeholder agreement.
2. **Define behavior.** Explain identity and value semantics, cardinality and
   lifecycle transitions. For each important invariant record its source, owner,
   enforcement point and failing example. Include concurrency, retries/idempotency,
   atomicity or acceptable staleness where they affect correctness.
3. **Model representations.** Map logical concepts to the permitted storage
   engine and actual access patterns. Keep persistence, domain objects and public
   input/output/event shapes separately owned; document conversions and omissions.
4. **Design contracts and evolution.** Pin actual dialects/tools, define field
   semantics and map consumers. Check compatibility by reader/writer direction,
   supported versions and retained data, not a generic additive-change rule.
5. **Verify the handoff.** Trace every critical rule to enforcement and meaningful
   tests/evidence; identify gaps rather than passes. Review upstream decisions
   before building dependent artifacts. After an upstream revision, renew affected
   downstream designs and evidence; unresolved material business choices prevent
   an implementation-ready claim.

## Validate and Report

Schema parsing/linting, examples and type checks demonstrate structural contracts.
They do not prove authorization, business invariants, atomicity or safe migration.
Use behavioral, concurrency, security and consumer tests for those claims. Run
the smallest meaningful changed-component checks first, then affected direct and
transitive consumers after success, using the project's native entrypoints.
Planning proposes these stages; read-only modes inspect evidence and run only
authorized non-mutating checks. Missing tools or coverage remain explicit gaps.

Assess and review results follow the [model assessment template](templates/model-assessment.md)
exactly so different agents give comparably shaped answers. An Unfinished
Work Notice, when the task is not finished, is the only text allowed before it. Keep its sections,
summary labels, table columns, order and controlled vocabulary; use its empty,
out-of-scope and `unknown` markers and emit none of its comment guidance.
Design mode keeps the optional [model design template](templates/model-design.md).

Report the selected level, evidence revision, scenarios, important model decisions,
representation/consumer mapping, rejected alternatives, material questions and
verification limitations. Design handoffs include rollout/recovery limits when
applicable. Review findings identify violated rules and concrete counterexamples,
not preferences about naming or diagram style.

Respect existing instruction approvals, independent review and final delivery
gates. Do not execute downloaded code, deploy schemas, migrate production data
or mutate infrastructure from this skill. Normal infrastructure changes use OpenTofu through Taskfile/CI/CD. Any one-time
user-run exception follows the actual pinned SDLC; agents never execute local
mutations. Older pins retain their restrictions.

## Pinned SDLC Contract

Read the repository's pinned SDLC; this skill does not override its authority
or this skill's read-only/planning boundary. Deliver the requested scope using
existing patterns. Report optional improvements separately and leave them
unimplemented. Before substantial scope expansion, identify the concrete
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

- v9 and later: changed behavior and all affected direct/transitive consumers locally;
  every required affected CI job on the stable candidate. Docs/spec, backend
  and frontend changes skip unrelated jobs. Preserve required status names,
  validated selection and dependency stages. No blanket full-repository run.
- v8: the same affected local boundary, then complete required gates in CI.
  Neither v8 nor any later pin requires a duplicate full local run before CI. Missing CI
  cannot establish final acceptance; unknown impact needs investigation and
  justified CI fallback.
- v7: affected modules during iteration, then full required final-candidate
  checks/tests after review and fixes. Earlier pins retain their own contract.

During development and review fixes, pass changed-component checks before
consumer checks in dependency order. Include interfaces, errors, security,
timing, side effects, configuration, dependencies and generated outputs in
impact analysis. Failures block dependent stages; deduplicate checks, assess
old/new relationships for moves/deletions and group cycles. Reuse only proven-
fresh evidence. Read-only work assesses this evidence; planning specifies it.
Work on one active task per agent. Split oversized specs into bounded ordered
steps with prerequisites, acceptance mapping and focused validation; use linked
child specs for independently deliverable work and preserve overall acceptance.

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
