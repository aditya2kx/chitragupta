"""ADP RUN Advance deduction: recover wage advances recorded on /payroll.

Issue #623. An advance paid outside ADP (Zelle, cash) is recorded in
``employee_advances``. Before a payroll draft, each employee's ADP profile
Advance deduction is set so its goal equals the total of their advances and
the per-check amount equals what is still owed — Texas lets an advance come
out of the next regular paycheck in full (40 TAC §821.29). ADP keeps the goal
balance and stops deducting once it is repaid.

The one ADP write is People → <employee> → Earnings & deductions → Save. It
never opens a payroll. An advance edited down or deleted on /payroll lowers or
removes the deduction only while ADP shows nothing repaid yet; once a check
has taken some of it a lower goal needs a person. Default is a dry run.
"""

from __future__ import annotations

import argparse
import datetime
import os
import re
import sys
from dataclasses import dataclass
from typing import Any

ADVANCE = "Advance"


@dataclass(frozen=True)
class ProfileAdvance:
    """The Advance row on an employee's ADP profile, if there is one."""

    present: bool
    per_check_cents: int = 0
    goal_cents: int = 0
    balance_cents: int | None = None


@dataclass(frozen=True)
class AdvanceEdit:
    per_check_cents: int
    goal_cents: int
    remove: bool = False


class AdvanceGoalLowered(ValueError):
    pass


def cents(text: str | None) -> int | None:
    digits = re.sub(r"[^0-9.\-]", "", text or "")
    if not digits or digits in {".", "-"}:
        return None
    return round(float(digits) * 100)


def plan_advance_edit(goal_cents: int, state: ProfileAdvance) -> AdvanceEdit | None:
    """What to type on the profile so ADP recovers ``goal_cents`` in total.

    None when ADP already carries this goal. Goal balance is what ADP says is
    still owed; with no reading the whole goal is treated as owed. A lower goal
    (0 removes the deduction) only when ADP shows nothing repaid yet.
    """
    if not state.present:
        if goal_cents <= 0:
            return None
        return AdvanceEdit(per_check_cents=goal_cents, goal_cents=goal_cents)
    if state.goal_cents == goal_cents:
        return None
    if state.goal_cents > goal_cents:
        if state.balance_cents != state.goal_cents:
            raise AdvanceGoalLowered(
                f"ADP goal {state.goal_cents} > recorded advances {goal_cents} "
                f"and balance {state.balance_cents} shows it partly repaid"
            )
        if goal_cents <= 0:
            return AdvanceEdit(per_check_cents=0, goal_cents=0, remove=True)
        return AdvanceEdit(per_check_cents=goal_cents, goal_cents=goal_cents)
    owed_before = state.goal_cents if state.balance_cents is None else state.balance_cents
    owed = owed_before + (goal_cents - state.goal_cents)
    return AdvanceEdit(per_check_cents=owed, goal_cents=goal_cents)


def _check_store(store: str) -> None:
    if not re.fullmatch(r"[a-z_]+", store):
        raise ValueError(f"bad store {store!r}")


def advance_goals(store: str) -> dict[str, int]:
    """Total recorded advances per employee, in cents (latest version of each, deleted ones excluded)."""
    from core.datastore import fq, read_query  # noqa: PLC0415

    _check_store(store)
    rows = read_query(
        "SELECT employee, SUM(amount_cents) AS goal_cents FROM ("
        f"  SELECT * FROM {fq('employee_advances')} WHERE store = '{store}'"
        "  QUALIFY ROW_NUMBER() OVER (PARTITION BY advance_id ORDER BY created_at DESC) = 1"
        ") WHERE NOT IFNULL(deleted, FALSE) GROUP BY employee HAVING goal_cents > 0"
    )
    return {r["employee"]: int(r["goal_cents"]) for r in rows}


def last_synced_goals(store: str) -> dict[str, int]:
    """Goal ADP was last confirmed to carry, per employee."""
    from core.datastore import fq, read_query  # noqa: PLC0415

    _check_store(store)
    rows = read_query(
        f"SELECT employee, goal_cents FROM {fq('employee_advance_adp_sync')} "
        f"WHERE store = '{store}' AND status IN ('applied', 'current') "
        "QUALIFY ROW_NUMBER() OVER (PARTITION BY employee ORDER BY synced_at DESC) = 1"
    )
    return {r["employee"]: int(r["goal_cents"]) for r in rows}


def pending_goals(goals: dict[str, int], synced: dict[str, int]) -> dict[str, int]:
    """Employees whose ADP goal differs from their advances; 0 once all were deleted."""
    targets = {e: 0 for e, g in synced.items() if g > 0} | goals
    return {e: g for e, g in targets.items() if synced.get(e, 0) != g}


def record_sync(
    *,
    store: str,
    employee: str,
    goal_cents: int,
    status: str,
    edit: AdvanceEdit | None = None,
    before: ProfileAdvance | None = None,
    error: str = "",
) -> None:
    from core.datastore import load_rows  # noqa: PLC0415

    load_rows(
        "employee_advance_adp_sync",
        [{
            "store": store,
            "employee": employee,
            "goal_cents": goal_cents,
            "per_check_cents": edit.per_check_cents if edit else None,
            "adp_goal_before_cents": before.goal_cents if before and before.present else None,
            "adp_balance_cents": before.balance_cents if before else None,
            "status": status,
            "error": error[:500] or None,
            "synced_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        }],
        column_bq_types={
            "per_check_cents": "INT64",
            "adp_goal_before_cents": "INT64",
            "adp_balance_cents": "INT64",
            "error": "STRING",
            "synced_at": "TIMESTAMP",
        },
    )


# ── ADP page steps ──────────────────────────────────────────────────


def _tid(page, test_id: str):
    return page.locator(f"[data-test-id='{test_id}']")


def close_profile(page) -> None:
    """Close the Employee profile panel; it covers the left nav while open."""
    if not page.get_by_text("Employee profile", exact=True).locator("visible=true").count():
        return
    page.locator("sdf-icon-button:visible").first.click()
    page.wait_for_timeout(2000)


def open_profile_deductions(page, employee: str) -> None:
    close_profile(page)
    cells = _tid(page, "active-name-cell-button")
    # Right after sign-in RUN is still painting home and can swallow the click.
    for _ in range(2):
        _tid(page, "People-btn").first.wait_for(timeout=30_000)
        page.wait_for_timeout(2000)
        _tid(page, "People-btn").first.click()
        try:
            cells.first.wait_for(timeout=20_000)
            break
        except Exception:  # noqa: BLE001
            continue
    cell = cells.filter(has_text=re.compile(rf"^\s*{re.escape(employee)}\s*$"))
    if not cell.count():
        raise RuntimeError(
            f"[adp_advance] BREADCRUMB no_employee {employee!r} not in People directory"
        )
    cell.first.click()
    page.wait_for_timeout(6000)
    page.get_by_text("Earnings & deductions", exact=True).locator("visible=true").first.click()
    _tid(page, "add-deduction-button").first.wait_for(timeout=30_000)
    page.wait_for_timeout(1500)


def _field_value(page, test_id: str) -> str:
    loc = _tid(page, test_id)
    if not loc.count():
        return ""
    # SDF selects expose no value; the label shown sits in #selected-label.
    # A saved deduction's name is an sdf-readonly-field with plain text.
    return loc.first.evaluate(
        """e => {
          const root = e.shadowRoot || e;
          const sel = root.querySelector('#selected-label');
          if (sel) return sel.textContent.trim();
          const input = root.querySelector('input') || e.querySelector('input');
          if (input) return input.value;
          return e.tagName === 'SDF-READONLY-FIELD' ? (e.textContent || '').trim() : '';
        }"""
    )


def _deduction_names(page) -> list[str]:
    names: list[str] = []
    i = 0
    while _tid(page, f"deduction-{i}-container").count():
        names.append(_field_value(page, f"deduction-{i}-long-name").strip())
        i += 1
    return names


def read_profile_advance(page) -> tuple[ProfileAdvance, int | None]:
    """The Advance row and its index on the open Earnings & deductions page."""
    for i, name in enumerate(_deduction_names(page)):
        if name.lower() == ADVANCE.lower():
            return (
                ProfileAdvance(
                    present=True,
                    per_check_cents=cents(_field_value(page, f"deduction-{i}-value")) or 0,
                    goal_cents=cents(_field_value(page, f"deduction-{i}-goal-amount")) or 0,
                    balance_cents=cents(_field_value(page, f"deduction-{i}-goal-balance")),
                ),
                i,
            )
    return ProfileAdvance(present=False), None


def _choose(page, test_id: str, label: str) -> None:
    if _field_value(page, test_id).strip().lower() == label.lower():
        return
    host = _tid(page, test_id).first
    host.locator(".trigger-button").first.click()
    page.wait_for_timeout(600)
    host.locator(f"sdf-select-item[aria-label='{label}']").first.click()
    page.wait_for_timeout(600)
    shown = _field_value(page, test_id).strip()
    if shown.lower() != label.lower():
        raise RuntimeError(
            f"[adp_advance] BREADCRUMB select_mismatch {test_id} want={label!r} shown={shown!r}"
        )


def _type_money(page, test_id: str, amount_cents: int) -> None:
    box = _tid(page, test_id).first.locator("input").first
    box.click()
    box.press("Meta+A")
    box.press("Backspace")
    box.type(f"{amount_cents / 100:.2f}", delay=20)
    box.press("Tab")
    page.wait_for_timeout(400)
    shown = cents(_field_value(page, test_id))
    if shown != amount_cents:
        raise RuntimeError(
            f"[adp_advance] BREADCRUMB money_mismatch {test_id} want={amount_cents} shown={shown}"
        )


def fill_advance(page, index: int | None, edit: AdvanceEdit) -> int:
    """Type the edit into the Advance row (adding one if needed). Returns its index."""
    if index is None:
        index = len(_deduction_names(page))
        _tid(page, "add-deduction-button").first.click()
        _tid(page, f"deduction-{index}-long-name").first.wait_for(timeout=10_000)
        _choose(page, f"deduction-{index}-long-name", ADVANCE)
    _type_money(page, f"deduction-{index}-value", edit.per_check_cents)
    _choose(page, f"deduction-{index}-has-goal-amount", "Yes")
    _type_money(page, f"deduction-{index}-goal-amount", edit.goal_cents)
    return index


def remove_advance(page, index: int) -> None:
    """Stop the Advance deduction (ADP asks to confirm stopping it permanently)."""
    _tid(page, f"deduction-{index}-delete").first.click()
    pane = _tid(page, "deductions-confirm-delete").first
    pane.get_by_role("button", name="OK").first.click(timeout=10_000)
    page.wait_for_timeout(1500)


def save_profile(page) -> None:
    btn = _tid(page, "edit-save-button").first
    label = (btn.inner_text() or "").strip()
    if label != "Save":
        raise RuntimeError(f"[adp_advance] BREADCRUMB unexpected_save_label {label!r}")
    btn.click()
    page.wait_for_timeout(5000)
    errors = page.locator("sdf-alert[status='error']:visible, [role=alert]:visible")
    if errors.count():
        raise RuntimeError(
            f"[adp_advance] BREADCRUMB save_error {errors.first.inner_text()[:200]!r}"
        )


def sync_employee(page, *, store: str, employee: str, goal_cents: int, apply: bool) -> str:
    """Bring one employee's ADP Advance goal to ``goal_cents``. Returns the status."""
    open_profile_deductions(page, employee)
    before, index = read_profile_advance(page)
    try:
        edit = plan_advance_edit(goal_cents, before)
    except AdvanceGoalLowered as exc:
        print(f"[adp_advance] BREADCRUMB goal_lowered store={store} {employee!r} {exc}")
        if apply:
            record_sync(store=store, employee=employee, goal_cents=goal_cents,
                        status="skipped_goal_lowered", before=before, error=str(exc))
        return "skipped_goal_lowered"
    print(f"[adp_advance] {employee!r} adp={before} goal={goal_cents} edit={edit}")
    if edit is None:
        if apply:
            record_sync(store=store, employee=employee, goal_cents=goal_cents,
                        status="current", before=before)
        return "current"
    if not apply:
        return "dry_run"
    try:
        if edit.remove:
            remove_advance(page, index)
        else:
            index = fill_advance(page, index, edit)
        save_profile(page)
        open_profile_deductions(page, employee)
        after, _ = read_profile_advance(page)
        ok = not after.present if edit.remove else after.present and after.goal_cents == goal_cents
        if not ok:
            raise RuntimeError(
                f"[adp_advance] BREADCRUMB readback_mismatch {employee!r} want={goal_cents} after={after}"
            )
    except Exception as exc:
        record_sync(store=store, employee=employee, goal_cents=goal_cents,
                    status="fail", edit=edit, before=before, error=repr(exc))
        raise
    record_sync(store=store, employee=employee, goal_cents=goal_cents,
                status="applied", edit=edit, before=before)
    print(f"[adp_advance] applied {employee!r} goal={goal_cents} per_check={edit.per_check_cents}")
    return "applied"


def sync_advances(page, *, store: str, goals: dict[str, int], apply: bool) -> dict[str, str]:
    """One status per employee. A failure for one person never stops the rest."""
    out: dict[str, str] = {}
    for employee, goal in sorted(goals.items()):
        try:
            out[employee] = sync_employee(
                page, store=store, employee=employee, goal_cents=goal, apply=apply
            )
        except Exception as exc:  # noqa: BLE001
            print(f"[adp_advance] BREADCRUMB sync_failed store={store} {employee!r} {exc!r}")
            out[employee] = "fail"
    return out


def advance_write_enabled() -> bool:
    return os.environ.get("BHAGA_ADP_ADVANCE_WRITE", "1").strip().lower() not in {
        "0", "false", "no", "off",
    }


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--store", required=True)
    p.add_argument("--employee", default="", help="Only this employee (ADP 'Last, First').")
    p.add_argument("--apply", action="store_true", help="Save in ADP (default: dry run).")
    args = p.parse_args(argv)
    os.environ.setdefault("BHAGA_DATASTORE", "bigquery")
    goals = pending_goals(advance_goals(args.store), last_synced_goals(args.store))
    if args.employee:
        goals = {e: g for e, g in goals.items() if e == args.employee}
    print(f"[adp_advance] store={args.store} pending={goals} apply={args.apply}")
    if not goals:
        return 0
    from skills.adp_run_automation.runner import adp_session  # noqa: PLC0415

    with adp_session(store=args.store, headed=False) as (_ctx, page):
        statuses = sync_advances(page, store=args.store, goals=goals, apply=args.apply)
    print(f"[adp_advance] done {statuses}")
    return 1 if "fail" in statuses.values() else 0


if __name__ == "__main__":
    sys.exit(main())
