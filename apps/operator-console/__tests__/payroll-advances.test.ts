import { describe, expect, it } from "vitest";
import { LOCKED_MESSAGE, advanceEditProblems, sameDetails } from "@/lib/payroll/advances";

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
