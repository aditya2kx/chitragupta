"use client";

import { Badge } from "@/components/ui/badge";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { AdvanceDrawer } from "@/components/drawers/AdvanceDrawer";
import { formatCents, formatDate } from "@/lib/format";
import type { EmployeeAdvanceRow } from "@/lib/bq/queries";

function AdpStatus({ row }: { row: EmployeeAdvanceRow }) {
  const owed = row.adp_balance_cents != null ? ` · ${formatCents(row.adp_balance_cents)} owed` : "";
  switch (row.adp_status) {
    case "in_adp":
      return <Badge variant="secondary">{row.locked ? "In payroll" : "In ADP"}{owed}</Badge>;
    case "next_draft":
      return <Badge variant="outline">Next ADP draft</Badge>;
    case "failed":
      return <Badge variant="destructive">ADP update failed</Badge>;
    default: {
      const never: never = row.adp_status;
      return never;
    }
  }
}

export function AdvancesTable({
  rows,
  employees,
  today,
  canEdit,
}: {
  rows: EmployeeAdvanceRow[];
  employees: string[];
  today: string;
  canEdit: boolean;
}) {
  if (!rows.length) {
    return <p className="text-sm text-muted-foreground">No advances recorded.</p>;
  }
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Paid</TableHead>
          <TableHead>Employee</TableHead>
          <TableHead className="text-right">Amount</TableHead>
          <TableHead>Paid by</TableHead>
          <TableHead>Note</TableHead>
          <TableHead>Proof</TableHead>
          <TableHead>ADP</TableHead>
          {canEdit ? <TableHead className="sr-only">Edit</TableHead> : null}
        </TableRow>
      </TableHeader>
      <TableBody>
        {rows.map((r) => (
          <TableRow key={r.advance_id}>
            <TableCell className="whitespace-nowrap">{formatDate(r.paid_on)}</TableCell>
            <TableCell className="whitespace-nowrap">{r.employee}</TableCell>
            <TableCell className="text-right tabular-nums">{formatCents(r.amount_cents)}</TableCell>
            <TableCell>{r.method ?? "—"}</TableCell>
            <TableCell className="max-w-56 truncate text-muted-foreground">{r.note || "—"}</TableCell>
            <TableCell>
              {r.attachments.length ? (
                <span className="flex flex-wrap gap-x-3 gap-y-1">
                  {r.attachments.map((a) => (
                    <a
                      key={a.uri}
                      href={`/api/payroll/advances/file?uri=${encodeURIComponent(a.uri)}`}
                      target="_blank"
                      rel="noreferrer"
                      className="max-w-40 truncate text-primary underline-offset-4 hover:underline"
                    >
                      {a.filename}
                    </a>
                  ))}
                </span>
              ) : (
                <span className="text-muted-foreground">None yet</span>
              )}
            </TableCell>
            <TableCell>
              <AdpStatus row={r} />
            </TableCell>
            {canEdit ? (
              <TableCell className="text-right">
                <AdvanceDrawer employees={employees} today={today} advance={r} />
              </TableCell>
            ) : null}
          </TableRow>
        ))}
      </TableBody>
    </Table>
  );
}
