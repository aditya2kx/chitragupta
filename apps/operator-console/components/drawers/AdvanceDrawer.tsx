"use client";

import { useRef, useState } from "react";
import { XIcon } from "lucide-react";
import { useRouter } from "next/navigation";
import {
  Sheet,
  SheetContent,
  SheetDescription,
  SheetFooter,
  SheetHeader,
  SheetTitle,
  SheetTrigger,
} from "@/components/ui/sheet";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import {
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
} from "@/components/ui/select";
import { EmployeeCombobox } from "@/components/filters/EmployeeCombobox";
import type { EmployeeAdvanceRow } from "@/lib/bq/queries";

const METHODS = ["Zelle", "Cash", "Venmo", "Other"] as const;

/** Record a wage advance, or (with `advance`) edit, add proof to, or delete one. */
export function AdvanceDrawer({
  employees,
  today,
  advance,
}: {
  employees: string[];
  today: string;
  advance?: EmployeeAdvanceRow;
}) {
  const router = useRouter();
  const editing = Boolean(advance);
  const locked = advance?.locked ?? false;
  const initial = () => ({
    employee: advance?.employee ?? "",
    amount: advance ? (advance.amount_cents / 100).toFixed(2) : "",
    paidOn: advance?.paid_on ?? today,
    method: advance?.method ?? "Zelle",
    note: advance?.note ?? "",
  });
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(initial);
  const [files, setFiles] = useState<File[]>([]);
  const [removeUris, setRemoveUris] = useState<string[]>([]);
  const [pending, setPending] = useState(false);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [status, setStatus] = useState<{ text: string; error: boolean } | null>(null);
  const picker = useRef<HTMLInputElement>(null);
  const set = (patch: Partial<ReturnType<typeof initial>>) => setForm((f) => ({ ...f, ...patch }));
  const toggleRemove = (uri: string) =>
    setRemoveUris((u) => (u.includes(uri) ? u.filter((x) => x !== uri) : [...u, uri]));

  function reset() {
    setForm(initial());
    setFiles([]);
    setRemoveUris([]);
    setConfirmDelete(false);
    setStatus(null);
  }

  async function send(intent: "create" | "update" | "delete") {
    const fd = new FormData();
    fd.set("intent", intent);
    if (advance) fd.set("advanceId", advance.advance_id);
    if (intent !== "delete") {
      const n = Number(form.amount);
      if (!form.employee.trim() || Number.isNaN(n) || n <= 0) {
        setStatus({ text: "Employee and a positive amount are required.", error: true });
        return;
      }
      if (intent === "create" && !files.length) {
        setStatus({ text: "Attach the payment screenshot or the agreement.", error: true });
        return;
      }
      fd.set("employee", form.employee.trim());
      fd.set("amount", String(n));
      fd.set("paidOn", form.paidOn);
      fd.set("method", form.method);
      fd.set("note", form.note.trim());
      for (const f of files) fd.append("files", f);
      for (const uri of removeUris) fd.append("removeUris", uri);
    }
    setPending(true);
    setStatus({ text: intent === "delete" ? "Deleting…" : "Saving…", error: false });
    try {
      const res = await fetch("/api/payroll/advances", { method: "POST", body: fd });
      const body = await res.json().catch(() => ({}));
      if (!res.ok) {
        setStatus({ text: body.error ?? res.statusText, error: true });
        return;
      }
      setOpen(false);
      router.refresh();
    } finally {
      setPending(false);
    }
  }

  return (
    <Sheet
      open={open}
      onOpenChange={(o) => {
        setOpen(o);
        if (o) reset();
      }}
    >
      <SheetTrigger
        render={
          editing ? (
            <Button variant="ghost" size="sm" className="min-h-11 sm:min-h-7">
              Edit
            </Button>
          ) : (
            <Button variant="outline" size="sm" className="min-h-11 sm:min-h-8">
              Add advance…
            </Button>
          )
        }
      />
      <SheetContent className="w-full max-w-lg overflow-y-auto">
        <SheetHeader>
          <SheetTitle>{editing ? "Edit wage advance" : "Wage advance"}</SheetTitle>
          <SheetDescription>
            {locked
              ? "Already in a payroll: the amount and employee are fixed. You can still change the date, how it was paid, the note, and add proof."
              : "Money already paid outside ADP. The next ADP draft sets this person's Advance deduction so it comes out of their next paycheck; ADP stops once it is repaid."}
          </SheetDescription>
        </SheetHeader>

        <div className="flex flex-col gap-4 px-4">
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="adv-employee">Employee</Label>
            {locked ? (
              <Input id="adv-employee" value={form.employee} disabled />
            ) : (
              <EmployeeCombobox
                id="adv-employee"
                value={form.employee}
                options={employees}
                onChange={(employee) => set({ employee })}
              />
            )}
          </div>
          <div className="grid grid-cols-2 gap-3">
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="adv-amount">Amount ($)</Label>
              <Input
                id="adv-amount"
                type="number"
                inputMode="decimal"
                min={0}
                step="0.01"
                value={form.amount}
                disabled={locked}
                onChange={(e) => set({ amount: e.target.value })}
              />
            </div>
            <div className="flex flex-col gap-1.5">
              <Label htmlFor="adv-paid-on">Date paid</Label>
              <Input
                id="adv-paid-on"
                type="date"
                max={today}
                value={form.paidOn}
                onChange={(e) => set({ paidOn: e.target.value })}
              />
            </div>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="adv-method">Paid by</Label>
            <Select value={form.method} onValueChange={(v) => set({ method: v ?? "Zelle" })}>
              <SelectTrigger id="adv-method" className="h-10 w-full">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                {METHODS.map((m) => (
                  <SelectItem key={m} value={m}>
                    {m}
                  </SelectItem>
                ))}
              </SelectContent>
            </Select>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="adv-files">Proof (screenshots or PDF)</Label>
            {advance?.attachments.length || files.length ? (
              <ul className="flex flex-col divide-y rounded-md border text-sm">
                {advance?.attachments.map((a) => {
                  const removing = removeUris.includes(a.uri);
                  return (
                    <li key={a.uri} className="flex min-h-11 items-center gap-2 px-3 sm:min-h-9">
                      <a
                        href={`/api/payroll/advances/file?uri=${encodeURIComponent(a.uri)}`}
                        target="_blank"
                        rel="noreferrer"
                        className={`flex-1 truncate underline-offset-4 hover:underline ${
                          removing ? "text-muted-foreground line-through" : "text-primary"
                        }`}
                      >
                        {a.filename}
                      </a>
                      <Button
                        variant="ghost"
                        size="sm"
                        className="min-h-9 sm:min-h-7"
                        onClick={() => toggleRemove(a.uri)}
                      >
                        {removing ? "Undo" : "Remove"}
                      </Button>
                    </li>
                  );
                })}
                {files.map((f, i) => (
                  <li key={`${f.name}-${i}`} className="flex min-h-11 items-center gap-2 px-3 sm:min-h-9">
                    <span className="flex-1 truncate">{f.name}</span>
                    <span className="text-xs text-muted-foreground">new</span>
                    <Button
                      variant="ghost"
                      size="icon-sm"
                      aria-label={`Remove ${f.name}`}
                      onClick={() => setFiles((all) => all.filter((_, j) => j !== i))}
                    >
                      <XIcon />
                    </Button>
                  </li>
                ))}
              </ul>
            ) : null}
            <input
              ref={picker}
              id="adv-files"
              type="file"
              multiple
              accept="image/*,application/pdf"
              className="hidden"
              onChange={(e) => {
                const picked = Array.from(e.target.files ?? []);
                setFiles((all) => [...all, ...picked]);
                e.target.value = "";
              }}
            />
            <Button
              variant="outline"
              className="min-h-11 w-full sm:min-h-9"
              onClick={() => picker.current?.click()}
            >
              Add files…
            </Button>
            <p className="text-xs text-muted-foreground">
              The payment and the employee agreeing to repay it from their next check. Pick as many
              as you need, a few at a time if you like.
            </p>
          </div>
          <div className="flex flex-col gap-1.5">
            <Label htmlFor="adv-note">Note (optional)</Label>
            <Input
              id="adv-note"
              placeholder="Power bill"
              value={form.note}
              onChange={(e) => set({ note: e.target.value })}
            />
          </div>

          {status ? (
            <p className={`text-sm ${status.error ? "text-destructive" : "text-muted-foreground"}`}>
              {status.text}
            </p>
          ) : null}
        </div>

        <SheetFooter>
          <Button
            onClick={() => void send(editing ? "update" : "create")}
            disabled={pending}
            className="min-h-11 sm:min-h-9"
          >
            {pending ? "Saving…" : editing ? "Save" : "Add advance"}
          </Button>
          {editing && !locked ? (
            <Button
              variant={confirmDelete ? "destructive" : "outline"}
              onClick={() => (confirmDelete ? void send("delete") : setConfirmDelete(true))}
              disabled={pending}
              className="min-h-11 sm:min-h-9"
            >
              {confirmDelete ? "Tap again to delete" : "Delete advance"}
            </Button>
          ) : null}
        </SheetFooter>
      </SheetContent>
    </Sheet>
  );
}
