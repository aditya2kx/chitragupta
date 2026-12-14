import "server-only";
import { randomUUID } from "node:crypto";
import { Storage } from "@google-cloud/storage";

// Proof for a wage advance (payment screenshot, the employee's agreement).
// Private bucket; the console streams files back through an IAP-protected route.
const BUCKET = process.env.ADVANCE_DOCS_BUCKET || "jarvis-payroll-advance-docs";

export const MAX_ADVANCE_FILES = 10;
export const MAX_ADVANCE_FILE_BYTES = 10 * 1024 * 1024;

export interface AdvanceAttachment {
  uri: string;
  filename: string;
  content_type: string;
  size_bytes: number;
}

let storage: Storage | null = null;
function gcs(): Storage {
  storage ??= new Storage();
  return storage;
}

export function isAllowedAdvanceFile(type: string): boolean {
  return type.startsWith("image/") || type === "application/pdf";
}

function safeName(name: string): string {
  return name.replace(/[^\w.\-]+/g, "_").slice(-120) || "file";
}

export async function uploadAdvanceFiles(
  store: string,
  advanceId: string,
  files: File[],
): Promise<AdvanceAttachment[]> {
  const out: AdvanceAttachment[] = [];
  for (const file of files) {
    // Unique per upload: the console may create objects but never overwrite them.
    const path = `${store}/${advanceId}/${randomUUID().slice(0, 8)}-${safeName(file.name)}`;
    await gcs()
      .bucket(BUCKET)
      .file(path)
      .save(Buffer.from(await file.arrayBuffer()), {
        contentType: file.type,
        resumable: false,
        preconditionOpts: { ifGenerationMatch: 0 },
      });
    out.push({
      uri: `gs://${BUCKET}/${path}`,
      filename: file.name,
      content_type: file.type,
      size_bytes: file.size,
    });
  }
  return out;
}

/** Object path for a gs:// URI in this store's folder, or null if it is anything else. */
export function advanceObjectPath(store: string, uri: string): string | null {
  const prefix = `gs://${BUCKET}/${store}/`;
  if (!uri.startsWith(prefix) || uri.includes("..")) return null;
  return uri.slice(`gs://${BUCKET}/`.length);
}

export async function readAdvanceFile(
  path: string,
): Promise<{ body: Buffer; contentType: string }> {
  const file = gcs().bucket(BUCKET).file(path);
  const [[body], [meta]] = await Promise.all([file.download(), file.getMetadata()]);
  return { body, contentType: meta.contentType || "application/octet-stream" };
}
