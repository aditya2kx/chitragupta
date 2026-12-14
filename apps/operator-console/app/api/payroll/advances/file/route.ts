import { NextRequest, NextResponse } from "next/server";
import { operatorEmail } from "@/lib/auth/identity";
import { ACCESS_DENIED_MESSAGE, getAccess } from "@/lib/access/server";
import { canSection } from "@/lib/access/policy";
import { currentStore } from "@/lib/config/current-store";
import { advanceObjectPath, readAdvanceFile } from "@/lib/payroll/advanceFiles";

export async function GET(req: NextRequest) {
  try {
    await operatorEmail();
  } catch (e) {
    return NextResponse.json({ error: e instanceof Error ? e.message : "unauthorized" }, { status: 403 });
  }
  const access = await getAccess();
  if (access.error || !canSection(access.grant, "payroll", "advances")) {
    return NextResponse.json({ error: access.error ?? ACCESS_DENIED_MESSAGE }, { status: 403 });
  }
  const path = advanceObjectPath(await currentStore(), req.nextUrl.searchParams.get("uri") ?? "");
  if (!path) return NextResponse.json({ error: "not found" }, { status: 404 });
  const { body, contentType } = await readAdvanceFile(path);
  return new NextResponse(new Uint8Array(body), {
    headers: {
      "Content-Type": contentType,
      "Content-Disposition": "inline",
      "Cache-Control": "private, max-age=300",
    },
  });
}
