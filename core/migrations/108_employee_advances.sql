-- 108_employee_advances.sql
-- Issue #623: wage advances paid outside ADP (e.g. Zelle), recorded on /payroll
-- and recovered through ADP's per-employee "Advance" deduction.
--
-- employee_advances           one row per version of an advance, insert-only:
--                             an edit or delete (deleted = TRUE) is a new row
--                             with the same advance_id; the latest created_at
--                             wins, so superseded versions stay as history.
-- employee_advance_files      proof for an advance (payment screenshot, the
--                             employee's agreement) as gs:// objects; insert-only,
--                             so files can be added after the advance. Removing
--                             one is a new row for the same uri with removed =
--                             TRUE (latest per uri wins; the object is kept).
-- employee_advance_adp_sync   one row per attempt to set an employee's ADP
--                             Advance goal, insert-only. goal_cents is the total
--                             of that employee's advances; ADP keeps the goal
--                             balance and stops deducting once it is repaid.
--
-- Apply: BHAGA_DATASTORE=bigquery python3 -c
--   "from core.datastore import ensure_schema; print(ensure_schema())"
-- (and again with BHAGA_BQ_DATASET=bhaga_houston for Houston).

CREATE TABLE IF NOT EXISTS `jarvis-bhaga-prod.bhaga.employee_advances` (
  store STRING NOT NULL,
  advance_id STRING NOT NULL,
  employee STRING NOT NULL,
  amount_cents INT64 NOT NULL,
  paid_on DATE NOT NULL,
  method STRING,
  note STRING,
  created_by STRING,
  created_at TIMESTAMP NOT NULL,
  deleted BOOL
);

CREATE TABLE IF NOT EXISTS `jarvis-bhaga-prod.bhaga.employee_advance_files` (
  store STRING NOT NULL,
  advance_id STRING NOT NULL,
  uri STRING NOT NULL,
  filename STRING,
  content_type STRING,
  size_bytes INT64,
  added_by STRING,
  added_at TIMESTAMP NOT NULL,
  removed BOOL
);

CREATE TABLE IF NOT EXISTS `jarvis-bhaga-prod.bhaga.employee_advance_adp_sync` (
  store STRING NOT NULL,
  employee STRING NOT NULL,
  goal_cents INT64 NOT NULL,
  per_check_cents INT64,
  adp_goal_before_cents INT64,
  adp_balance_cents INT64,
  status STRING NOT NULL,
  error STRING,
  synced_at TIMESTAMP NOT NULL
);
