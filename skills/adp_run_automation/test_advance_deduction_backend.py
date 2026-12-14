import pytest

from skills.adp_run_automation import advance_deduction_backend as adv
from skills.adp_run_automation.payroll_draft_backend import _sync_advance_deductions
from skills.adp_run_automation.advance_deduction_backend import (
    AdvanceEdit,
    AdvanceGoalLowered,
    ProfileAdvance,
    cents,
    pending_goals,
    plan_advance_edit,
)


def test_new_advance_comes_out_of_next_check_in_full():
    assert plan_advance_edit(15000, ProfileAdvance(present=False)) == AdvanceEdit(15000, 15000)


def test_goal_already_in_adp_is_left_alone():
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=15000)
    assert plan_advance_edit(15000, state) is None


def test_second_advance_after_partial_repayment_adds_to_what_is_owed():
    # $150 goal, $90 still owed after one short check; a new $100 advance.
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=9000)
    assert plan_advance_edit(25000, state) == AdvanceEdit(per_check_cents=19000, goal_cents=25000)


def test_unknown_balance_treats_whole_goal_as_owed():
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=None)
    assert plan_advance_edit(20000, state) == AdvanceEdit(per_check_cents=20000, goal_cents=20000)


@pytest.mark.parametrize("balance", [0, 9000, None])
def test_never_lowers_a_goal_once_anything_may_be_repaid(balance):
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=balance)
    with pytest.raises(AdvanceGoalLowered):
        plan_advance_edit(10000, state)
    with pytest.raises(AdvanceGoalLowered):
        plan_advance_edit(0, state)


def test_edited_down_before_any_check_lowers_the_goal():
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=15000)
    assert plan_advance_edit(10000, state) == AdvanceEdit(per_check_cents=10000, goal_cents=10000)


def test_deleted_before_any_check_removes_the_deduction():
    state = ProfileAdvance(present=True, per_check_cents=15000, goal_cents=15000, balance_cents=15000)
    assert plan_advance_edit(0, state) == AdvanceEdit(0, 0, remove=True)


def test_zero_goal_without_a_deduction_is_a_no_op():
    assert plan_advance_edit(0, ProfileAdvance(present=False)) is None


def test_pending_goals_skips_employees_adp_already_confirmed():
    goals = {"Diehl, Ariel": 15000, "King, JaLeiah": 5000}
    synced = {"Diehl, Ariel": 15000, "King, JaLeiah": 2500}
    assert pending_goals(goals, synced) == {"King, JaLeiah": 5000}


def test_pending_goals_targets_zero_when_every_advance_was_deleted():
    assert pending_goals({}, {"Diehl, Ariel": 15000, "Old, Removed": 0}) == {"Diehl, Ariel": 0}


def test_draft_skips_advance_sync_when_switched_off(monkeypatch):
    monkeypatch.setenv("BHAGA_ADP_ADVANCE_WRITE", "0")
    monkeypatch.setattr(adv, "advance_goals", lambda store: pytest.fail("read BQ"))
    assert _sync_advance_deductions(object(), store="houston") == {}


def test_draft_survives_an_advance_sync_failure(monkeypatch):
    monkeypatch.delenv("BHAGA_ADP_ADVANCE_WRITE", raising=False)
    monkeypatch.setattr(adv, "advance_goals", lambda store: {"Diehl, Ariel": 15000})
    monkeypatch.setattr(adv, "last_synced_goals", lambda store: {})

    def boom(*a, **k):
        raise RuntimeError("ADP down")

    monkeypatch.setattr(adv, "sync_advances", boom)
    assert "_error" in _sync_advance_deductions(object(), store="houston")


def test_draft_does_nothing_when_adp_already_has_every_goal(monkeypatch):
    monkeypatch.delenv("BHAGA_ADP_ADVANCE_WRITE", raising=False)
    monkeypatch.setattr(adv, "advance_goals", lambda store: {"Diehl, Ariel": 15000})
    monkeypatch.setattr(adv, "last_synced_goals", lambda store: {"Diehl, Ariel": 15000})
    monkeypatch.setattr(adv, "sync_advances", lambda *a, **k: pytest.fail("opened ADP"))
    assert _sync_advance_deductions(object(), store="houston") == {}


@pytest.mark.parametrize(
    ("text", "want"),
    [("$150.00", 15000), ("1,234.56", 123456), ("", None), ("$", None), ("0.10", 10)],
)
def test_cents_parses_adp_money(text, want):
    assert cents(text) == want
