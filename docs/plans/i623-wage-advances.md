# Wage advances on /payroll, recovered through ADP's Advance deduction — Issue #623

Issue #623 · Branch `fix/look-into-the-slack-threads-https` · bot account `jarvis-agent-bot328` · one branch = one coherent change · never self-merge · reply to every review comment · babysit after `gh pr create --base main` · push with `--no-verify` after `scripts/verify.py --full` passes locally.

Consulted: `CONTRIBUTING.md` (dev loop, evidence tiers), `docs/WORKFLOW.md`, `.cursor/rules/bhaga.mdc` (invariant 6, ADP writes), `.cursor/rules/user-preferences.mdc` (#27, #34, #37, B5), `docs/contributing/ui-polish.md` (D1, D2, D6, D8), `apps/operator-console/components/drawers/PerkDrawer.tsx` (Sheet + `EmployeeCombobox` pattern), `apps/operator-console/app/api/parse-restock/route.ts` (multipart upload route), `cloud/store_tasks/provision.sh` (bucket provisioning pattern), `skills/adp_run_automation/payroll_draft_backend.py:3074` (`run_live_preview`).

## Jam + evidence contract (approved 2026-12-13)

Option A: the advance is recorded once on `/payroll` (like a bonus), with proof uploaded as screenshots / PDF (not links). The nightly ADP draft sets the employee's ADP profile **Advance** deduction (Dollar, goal = total advanced) before it starts the payroll; ADP deducts it from the next check and stops at the goal. Gross pay is unchanged. Consent message skipped (operator already has Ariel's agreement).

- E1 Unit tests: partial-balance carry, never double-deducts, never lowers an ADP goal, failure in the hook never breaks the draft, no-op when already synced.
- E2 Live Houston ADP profile shows Advance $150 / goal $150 for Ariel Diehl (done 2026-12-13, readback `current`).
- E3 Dec 18 Houston draft Preview shows Advance −$150 for Ariel with gross unchanged (after the Mon 07:00 CT draft).
- E4 `/payroll` screenshot demoed to the operator before the PR.
- E5 (operator, 2026-12-13 demo): proof viewable later; edit every detail and delete before payroll; once a payroll has the advance, amount / employee / delete are locked but proof and description stay editable. Route e2e against a scratch dataset (create, edit, add proof later, open proof, lock refusals, delete, history kept).
- E6 (operator, second demo): several proof files per pick and across picks, remove a saved file (Undo before Save), an **Advance (deducted)** column in the per-employee table for the period that carries it, and the Houston Monday draft scheduled (`bhaga-payroll-draft-houston`, `30 7 * * 1`, window 11/30–12/13 verified for Dec 14). Scratch e2e 17/17 including file removal.

Evidence tier: unit-only
waiver: the change writes a real ADP profile and the sandbox has no ADP profile surface; E2 and E3 are live prod reads of the one real advance instead.

## Invariants

- Payroll draft never clicks Approve / Submit / Off-cycle; the only new ADP write is the profile Advance deduction (one Save, then reopen + readback).
- Lowers or removes an ADP goal only while ADP's Goal balance equals the goal (nothing repaid); otherwise `AdvanceGoalLowered` → `skipped_goal_lowered`. Deductions never exceed what was advanced.
- `employee_advances`, `employee_advance_files`, `employee_advance_adp_sync` are append-only (preference #31; `scripts/check_append_only_history.py`): edits and deletes are new versions.
- Money in integer cents (`amount_cents INT64`); dates America/Chicago; sandbox isolation via `BHAGA_BQ_DATASET`.
- A failed advance sync leaves a greppable `advance_sync_failed` breadcrumb and the draft continues.
- Proof files are create-only (`ifGenerationMatch: 0`, console SA has objectCreator + objectViewer, no delete) in private bucket `gs://jarvis-payroll-advance-docs`.

## Feature flag

Scope is additive: no existing payroll number changes (bonuses, tips, wages untouched); out of scope are off-cycle advances and recovering over several checks by a chosen schedule. Model routing per milestone (cost playbook): M1–M3 Sonnet; Opus only for the paid PR review.

Can it silently produce wrong numbers? Only by deducting the wrong amount, which the goal readback and the Preview guard; still flagged: `BHAGA_ADP_ADVANCE_WRITE` (Cloud Run env, default on) kills the ADP write; console `FEATURES.writeAdvances` hides the drawer. Both listed in `docs/FEATURE_FLAGS.md`.

## Milestone 1 — ADP Advance deduction sync (Sonnet)

`skills/adp_run_automation/advance_deduction_backend.py:55` `plan_advance_edit(goal_cents, state) -> AdvanceEdit | None`, `:285` `sync_employee(...)`, `:324` `sync_advances(...)`; hook `payroll_draft_backend.py:3050` `_sync_advance_deductions(page, *, store)` called at `:3119`. Tables in `core/migrations/108_employee_advances.sql`.

```bash
python3 -m pytest skills/adp_run_automation/test_advance_deduction_backend.py skills/adp_run_automation/test_payroll_draft_backend.py -q
```
Pass: all green.

## Milestone 2 — Console record + proof upload (Sonnet)

`app/api/payroll/advances/route.ts` (POST multipart: new advance or `advanceId` + files), `app/api/payroll/advances/file/route.ts` (GET, streams private object), `lib/payroll/advanceFiles.ts`, `lib/bq/queries.ts` `employeeAdvances` / `advanceExists`, `lib/bq/writes.ts` `addEmployeeAdvance` / `addEmployeeAdvanceFiles`, `components/drawers/AdvanceDrawer.tsx`, `components/payroll/AdvancesTable.tsx`, wired at `app/payroll/page.tsx:473` and `:652`; access section `advances` (`lib/access/registry.ts:71`); flag `lib/config/features.ts:33`. UI reuses Sheet, `EmployeeCombobox`, `Select`, `Table`, `Badge`; 44 px tap targets on mobile.

```bash
cd apps/operator-console && npx vitest run && npx eslint app components lib
```
Pass: all tests green, no lint errors.

## Milestone 3 — Provision + docs + verify (Sonnet)

```bash
bash apps/operator-console/scripts/provision_advance_docs.sh
python3 scripts/check_doc_freshness.py
python3 scripts/verify.py --full
```
Pass: bucket exists (uniform access, public access prevented); doc freshness and verify green. Docs in lock-step: `RUNBOOK.md` (wage advances + Houston migration 108), `.cursor/rules/bhaga.mdc` (invariant 6), `docs/FEATURE_FLAGS.md`, `skills/adp_run_automation/README.md`.

Post-merge: `BHAGA_BQ_DATASET=bhaga_houston` schema apply for Houston (also applies 107); E3 Preview check after the Monday draft.
