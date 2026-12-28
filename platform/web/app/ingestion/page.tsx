"use client";

import * as React from "react";
import Link from "next/link";
import { api, ApiError, type IngestResult } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, ErrorBox, Input,
  Label, Note, PageHeader, Stat, Table, Td, Th,
} from "@/components/ui";

export default function IngestionPage() {
  const [jobId, setJobId] = React.useState("");
  const [job, setJob] = React.useState<IngestResult | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);

  async function lookup(e: React.FormEvent) {
    e.preventDefault(); setErr(null); setJob(null);
    if (!jobId.trim()) return setErr(new Error("Enter a job id."));
    setBusy(true);
    try { setJob(await api<IngestResult>(`/api/v1/ingest/jobs/${encodeURIComponent(jobId.trim())}`)); }
    catch (e2) { setErr(e2 instanceof ApiError ? e2 : new Error(String(e2))); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Ingestion jobs"
        lead="Every upload becomes a job with the file's SHA-256, the declared provenance and a per-row rejection list. A job is never partially forgotten." />

      <div className="grid gap-5 lg:grid-cols-[320px_1fr]">
        <Card>
          <CardHeader><CardTitle>Look up a job</CardTitle>
            <CardDesc>The id is returned by the upload.</CardDesc></CardHeader>
          <CardBody>
            <form onSubmit={lookup} className="space-y-3">
              <div><Label htmlFor="j">Job id</Label>
                <Input id="j" value={jobId} onChange={(e) => setJobId(e.target.value)}
                       placeholder="a1b2c3…" /></div>
              <Button type="submit" disabled={busy}>{busy ? "Looking up…" : "Look up"}</Button>
            </form>
            <p className="mt-3 text-xs text-mutedfg">
              No upload yet? Start on the{" "}
              <Link href="/upload" className="text-accent hover:underline">Data upload</Link> page.
            </p>
          </CardBody>
        </Card>

        <div className="space-y-5">
          {err ? <ErrorBox error={err} /> : null}
          {!job && !err && (
            <Empty title="No job selected"
                   hint="Enter a job id on the left to see its acceptance and rejection detail." />
          )}
          {job && (
            <>
              <div className="grid gap-4 sm:grid-cols-3">
                <Stat label="Accepted" value={job.accepted} tone="good" />
                <Stat label="Rejected" value={job.rejected}
                      tone={job.rejected ? "bad" : undefined} />
                <Stat label="Rejection rate"
                      value={`${(100 * job.rejected / Math.max(1, job.accepted + job.rejected)).toFixed(1)}%`} />
              </div>

              <Card>
                <CardHeader><CardTitle>Rejections</CardTitle>
                  <CardDesc>Row numbers are the file&apos;s own, so a correction can be made in place.</CardDesc></CardHeader>
                <CardBody>
                  {job.rejections.length === 0 ? (
                    <p className="text-sm text-mutedfg">Every row was accepted.</p>
                  ) : (
                    <Table>
                      <thead><tr><Th className="w-20">Row</Th><Th className="w-56">Reason</Th>
                        <Th>Detail</Th></tr></thead>
                      <tbody>
                        {job.rejections.map((r, i) => (
                          <tr key={i}>
                            <Td className="tabular-nums">{r.row}</Td>
                            <Td><Badge tone="bad">{r.reason}</Badge></Td>
                            <Td className="text-xs text-mutedfg">{r.detail}</Td>
                          </tr>
                        ))}
                      </tbody>
                    </Table>
                  )}
                </CardBody>
              </Card>
            </>
          )}
          <Note>
            A rejected row is not coerced into validity. A timestamp that cannot be parsed, a
            provenance that was not declared, or a value whose nullity is unexplained is reported
            back rather than repaired by guess.
          </Note>
        </div>
      </div>
    </>
  );
}
