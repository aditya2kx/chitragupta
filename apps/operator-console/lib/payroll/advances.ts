/**
 * Cents to be deducted per employee on the payroll for ``periodStart``: an advance
 * belongs to the payroll that picked it up, or before that to the period it was
 * recorded in (the next draft after it was recorded is that period's).
 */
export function advancesForPeriod(
  advances: { employee: string; amount_cents: number; recorded_on: string; payroll_period_start: string | null }[],
  periods: { period_start: string; period_end: string }[],
  periodStart: string,
): Map<string, number> {
  const out = new Map<string, number>();
  for (const a of advances) {
    const start =
      a.payroll_period_start ??
      periods.find((p) => p.period_start <= a.recorded_on && a.recorded_on <= p.period_end)?.period_start;
    if (start === periodStart) out.set(a.employee, (out.get(a.employee) ?? 0) + a.amount_cents);
  }
  return out;
}

export interface AdvanceDetails {
  employee: string;
  amountCents: number;
  paidOn: string;
  method: string;
  note: string;
}

export const LOCKED_MESSAGE =
  "This advance is already in a payroll, so its amount and employee can't change and it can't be deleted.";

/** Problems with editing an advance; once locked only date, method, note and files may change. */
export function advanceEditProblems(
  current: { employee: string; amount_cents: number; locked: boolean },
  next: AdvanceDetails,
  known: Set<string>,
): string[] {
  const problems = detailProblems(next, known, current.employee);
  if (current.locked && (next.employee !== current.employee || next.amountCents !== current.amount_cents)) {
    problems.push(LOCKED_MESSAGE);
  }
  return problems;
}

export function detailProblems(d: AdvanceDetails, known: Set<string>, keepEmployee = ""): string[] {
  return [
    !(known.has(d.employee) || d.employee === keepEmployee) && "Pick an employee from the list.",
    !(d.amountCents > 0 && d.amountCents < 1_000_000) && "Amount must be between $0 and $10,000.",
    !/^\d{4}-\d{2}-\d{2}$/.test(d.paidOn) && "Date paid is required.",
  ].filter((p): p is string => Boolean(p));
}

export function sameDetails(
  current: { employee: string; amount_cents: number; paid_on: string; method: string | null; note: string | null },
  next: AdvanceDetails,
): boolean {
  return (
    current.employee === next.employee &&
    current.amount_cents === next.amountCents &&
    current.paid_on === next.paidOn &&
    (current.method ?? "") === next.method &&
    (current.note ?? "") === next.note
  );
}
