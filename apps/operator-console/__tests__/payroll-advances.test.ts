import { describe, expect, it } from "vitest";
import {
  LOCKED_MESSAGE,
  advanceEditProblems,
  advancesForPeriod,
  sameDetails,
} from "@/lib/payroll/advances";

describe("advancesForPeriod", () => {
  const periods = [
    { period_start: "2026-12-14", period_end: "2026-12-27" },
    { period_start: "2026-11-30", period_end: "2026-12-13" },
  ];
  const adv = (employee: string, amount_cents: number, recorded_on: string, payroll_period_start: string | null = null) =>
    ({ employee, amount_cents, recorded_on, payroll_period_start });

  it("puts an advance on the payroll of the period it was recorded in", () => {
    const m = advancesForPeriod([adv("Diehl, Ariel", 15000, "2026-12-13")], periods, "2026-11-30");
    expect(m.get("Diehl, Ariel")).toBe(15000);
    expect(advancesForPeriod([adv("Diehl, Ariel", 15000, "2026-12-13")], periods, "2026-12-14").size).toBe(0);
  });

  it("follows the payroll that actually picked it up", () => {
    const late = adv("Diehl, Ariel", 15000, "2026-12-14", "2026-11-30");
    expect(advancesForPeriod([late], periods, "2026-11-30").get("Diehl, Ariel")).toBe(15000);
  });

  it("adds up several advances for one person", () => {
    const m = advancesForPeriod(
      [adv("Diehl, Ariel", 15000, "2026-12-01"), adv("Diehl, Ariel", 5000, "2026-12-10")],
      periods,
      "2026-11-30",
    );
    expect(m.get("Diehl, Ariel")).toBe(20000);
  });
});

const known = new Set(["Diehl, Ariel", "King, JaLeiah"]);
const ariel = { employee: "Diehl, Ariel", amount_cents: 15000, locked: false };
const details = {
  employee: "Diehl, Ariel",
  amountCents: 15000,
  paidOn: "2026-12-12",
  method: "Zelle",
  note: "Power bill",
};

describe("advanceEditProblems", () => {
  it("lets amount and employee change before any payroll has it", () => {
    expect(advanceEditProblems(ariel, { ...details, amountCents: 10000 }, known)).toEqual([]);
    expect(advanceEditProblems(ariel, { ...details, employee: "King, JaLeiah" }, known)).toEqual([]);
  });

  it("freezes amount and employee once a payroll has it", () => {
    const locked = { ...ariel, locked: true };
    expect(advanceEditProblems(locked, { ...details, amountCents: 10000 }, known)).toContain(LOCKED_MESSAGE);
    expect(advanceEditProblems(locked, { ...details, employee: "King, JaLeiah" }, known)).toContain(
      LOCKED_MESSAGE,
    );
  });

  it("still allows date, method and note once locked", () => {
    const locked = { ...ariel, locked: true };
    expect(
      advanceEditProblems(locked, { ...details, paidOn: "2026-12-11", method: "Cash", note: "x" }, known),
    ).toEqual([]);
  });

  it("keeps an employee who has since left the canonical list", () => {
    const gone = { ...ariel, employee: "Former, Person" };
    expect(advanceEditProblems(gone, { ...details, employee: "Former, Person" }, known)).toEqual([]);
  });

  it("rejects a zero amount", () => {
    expect(advanceEditProblems(ariel, { ...details, amountCents: 0 }, known)).not.toEqual([]);
  });
});

describe("sameDetails", () => {
  it("skips a new version when nothing changed (files only)", () => {
    const row = { employee: "Diehl, Ariel", amount_cents: 15000, paid_on: "2026-12-12", method: "Zelle", note: "Power bill" };
    expect(sameDetails(row, details)).toBe(true);
    expect(sameDetails(row, { ...details, note: "Rent" })).toBe(false);
  });
});
