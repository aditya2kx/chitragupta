import { randomUUID } from "node:crypto";
import { revalidatePath } from "next/cache";
import { NextRequest, NextResponse } from "next/server";
import { operatorEmail } from "@/lib/auth/identity";
import { ACCESS_DENIED_MESSAGE, getAccess } from "@/lib/access/server";
import { canSection } from "@/lib/access/policy";
import { currentStore } from "@/lib/config/current-store";
import { FEATURES } from "@/lib/config/features";
import { employeeAdvance, listCanonicalEmployees } from "@/lib/bq/queries";
import {
  addEmployeeAdvance,
  addEmployeeAdvanceFiles,
  removeEmployeeAdvanceFiles,
} from "@/lib/bq/writes";
import {
  MAX_ADVANCE_FILE_BYTES,
  MAX_ADVANCE_FILES,
  isAllowedAdvanceFile,
  uploadAdvanceFiles,
} from "@/lib/payroll/advanceFiles";
import {
  LOCKED_MESSAGE,
  advanceEditProblems,
  detailProblems,
  sameDetails,
  type AdvanceDetails,
} from "@/lib/payroll/advances";

const fail = (error: string, status = 400) => NextResponse.json({ error }, { status });

// Multipart, not a server action: proof screenshots and PDFs exceed the 1 MB
// server-action body limit. intent: create (default) | update | delete.
// Edits and deletes insert a new version of the advance; nothing is overwritten.
export async function POST(req: NextRequest) {
  let by: string;
  try {
    by = await operatorEmail();
  } catch (e) {
    return fail(e instanceof Error ? e.message : "unauthorized", 403);
  }
  const access = await getAccess();
  if (access.error || !canSection(access.grant, "payroll", "advances")) {
    return fail(access.error ?? ACCESS_DENIED_MESSAGE, 403);
  }
  if (!FEATURES.writeAdvances) return fail("Wage advances are disabled", 403);

  const form = await req.formData();
  const intent = String(form.get("intent") ?? "create");
  const store = await currentStore();
  const details: AdvanceDetails = {
    employee: String(form.get("employee") ?? "").trim(),
    amountCents: Math.round(Number(form.get("amount")) * 100),
    paidOn: String(form.get("paidOn") ?? "").trim(),
    method: String(form.get("method") ?? "").trim() || "Zelle",
    note: String(form.get("note") ?? "").trim(),
  };
  const files = form.getAll("files").filter((f): f is File => f instanceof File && f.size > 0);
  const fileProblems = [
    intent === "create" && !files.length && "Attach the payment screenshot or the employee's agreement.",
    files.length > MAX_ADVANCE_FILES && `At most ${MAX_ADVANCE_FILES} files.`,
    files.some((f) => !isAllowedAdvanceFile(f.type)) && "Files must be images or PDFs.",
    files.some((f) => f.size > MAX_ADVANCE_FILE_BYTES) && "Each file must be under 10 MB.",
  ].filter((p): p is string => Boolean(p));

  const advanceId = intent === "create" ? randomUUID() : String(form.get("advanceId") ?? "").trim();
  const current = intent === "create" ? null : await employeeAdvance(store, advanceId);
  if (intent !== "create" && !current) return fail("That advance is not on record.", 404);
  const known = new Set((await listCanonicalEmployees(store)).map((r) => r.employee_name));

  try {
    if (intent === "delete") {
      if (current!.locked) return fail(LOCKED_MESSAGE, 409);
      await addEmployeeAdvance({
        store,
        advanceId,
        employee: current!.employee,
        amountCents: current!.amount_cents,
        paidOn: current!.paid_on,
        method: current!.method ?? "",
        note: current!.note ?? "",
        by,
        deleted: true,
      });
      revalidatePath("/payroll");
      return NextResponse.json({ ok: true, advanceId });
    }

    const removeUris = form.getAll("removeUris").map(String);
    const toRemove = (current?.attachments ?? []).filter((a) => removeUris.includes(a.uri));
    const problems = [
      ...(current ? advanceEditProblems(current, details, known) : detailProblems(details, known)),
      ...fileProblems,
      ...(toRemove.length !== removeUris.length ? ["That file is not on this advance."] : []),
    ];
    if (problems.length) {
      const locked = problems.includes(LOCKED_MESSAGE);
      return fail(problems.join(" "), locked ? 409 : 400);
    }
    if (!current || !sameDetails(current, details)) {
      await addEmployeeAdvance({ store, advanceId, ...details, by });
    }
    if (files.length) {
      await addEmployeeAdvanceFiles(store, advanceId, await uploadAdvanceFiles(store, advanceId, files), by);
    }
    await removeEmployeeAdvanceFiles(store, advanceId, toRemove, by);
    revalidatePath("/payroll");
    return NextResponse.json({ ok: true, advanceId });
  } catch (e) {
    return fail(e instanceof Error ? e.message : String(e), 500);
  }
}
