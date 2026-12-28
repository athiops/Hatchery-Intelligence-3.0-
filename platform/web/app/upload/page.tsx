"use client";

import * as React from "react";
import { API_BASE, principal, type IngestResult } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Input, Label, Note,
  PageHeader, Select, Table, Td, Th,
} from "@/components/ui";

export default function UploadPage() {
  const [hatchery, setHatchery] = React.useState("H1");
  const [kind, setKind] = React.useState("observation");
  const [prov, setProv] = React.useState("real");
  const [file, setFile] = React.useState<File | null>(null);
  const [result, setResult] = React.useState<IngestResult | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const [template, setTemplate] = React.useState<string[] | null>(null);

  React.useEffect(() => {
    fetch(`${API_BASE}/api/v1/ingest/templates/${kind}`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => setTemplate(j?.columns ?? null))
      .catch(() => setTemplate(null));
  }, [kind]);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null); setResult(null);
    if (!file) return setErr("Choose a CSV file first.");
    if (!/\.csv$/i.test(file.name)) return setErr("Only .csv files are accepted.");
    if (file.size > 20 * 1024 * 1024) return setErr("File exceeds the 20 MB limit.");
    const p = principal();
    if (!p) return setErr("Sign in first.");

    setBusy(true);
    const fd = new FormData();
    fd.append("hatchery_id", hatchery);
    fd.append("kind", kind);
    fd.append("declared_provenance", prov);
    fd.append("file", file);
    try {
      const res = await fetch(`${API_BASE}/api/v1/ingest/upload`, {
        method: "POST", body: fd, headers: { Authorization: `Bearer ${p.token}` },
      });
      const j = await res.json();
      if (!res.ok) throw new Error(typeof j.detail === "string" ? j.detail : JSON.stringify(j.detail));
      setResult(j as IngestResult);
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
    } finally { setBusy(false); }
  }

  function downloadTemplate() {
    if (!template) return;
    const url = URL.createObjectURL(new Blob([template.join(",") + "\n"], { type: "text/csv" }));
    const a = document.createElement("a");
    a.href = url; a.download = `${kind}_template.csv`; a.click();
    URL.revokeObjectURL(url);
  }

  return (
    <>
      <PageHeader title="Data upload"
        lead="Rows are validated individually. A row that fails is reported with its line number and the reason, never coerced or silently dropped." />

      <div className="grid gap-5 lg:grid-cols-[380px_1fr]">
        <Card>
          <CardHeader><CardTitle>Upload a CSV</CardTitle>
            <CardDesc>Provenance is declared by you, not inferred from the file.</CardDesc></CardHeader>
          <CardBody>
            <form onSubmit={submit} className="space-y-3">
              <div><Label htmlFor="h">Hatchery</Label>
                <Input id="h" value={hatchery} onChange={(e) => setHatchery(e.target.value)} /></div>
              <div><Label htmlFor="k">Record kind</Label>
                <Select id="k" value={kind} onChange={(e) => setKind(e.target.value)}>
                  <option value="observation">observation</option>
                  <option value="susceptibility">susceptibility</option>
                </Select></div>
              <div><Label htmlFor="p">Declared provenance</Label>
                <Select id="p" value={prov} onChange={(e) => setProv(e.target.value)}>
                  <option value="real">real</option>
                  <option value="synthetic">synthetic</option>
                  <option value="imported_published">imported_published</option>
                </Select></div>
              <div><Label htmlFor="f">CSV file</Label>
                <Input id="f" type="file" accept=".csv,text/csv"
                       onChange={(e) => setFile(e.target.files?.[0] ?? null)} /></div>
              {err && <p className="text-xs text-bad" role="alert">{err}</p>}
              <div className="flex gap-2">
                <Button type="submit" disabled={busy}>{busy ? "Uploading…" : "Upload"}</Button>
                <Button type="button" variant="outline" onClick={downloadTemplate}
                        disabled={!template}>Download template</Button>
              </div>
            </form>
          </CardBody>
        </Card>

        <div className="space-y-5">
          {template && (
            <Card>
              <CardHeader><CardTitle>Required columns</CardTitle>
                <CardDesc>A file missing any of these is refused whole, before any row is read.</CardDesc></CardHeader>
              <CardBody>
                <div className="flex flex-wrap gap-1.5">
                  {template.map((c) => (
                    <code key={c} className={`rounded px-1.5 py-0.5 text-[11px] ${
                      /measured_at|available_at|result_available_at/.test(c)
                        ? "bg-accent/10 text-accent" : "bg-muted text-mutedfg"}`}>{c}</code>
                  ))}
                </div>
                <p className="mt-2 text-xs text-mutedfg">
                  Highlighted columns are the timestamps the eligibility contract reads. Without
                  them a row cannot enter either endpoint.
                </p>
              </CardBody>
            </Card>
          )}

          {result && (
            <Card>
              <CardHeader><CardTitle>Ingestion result</CardTitle>
                <CardDesc>Job {result.job_id}</CardDesc></CardHeader>
              <CardBody>
                <div className="mb-4 flex gap-2">
                  <Badge tone="good">{result.accepted} accepted</Badge>
                  <Badge tone={result.rejected ? "bad" : "neutral"}>{result.rejected} rejected</Badge>
                </div>
                {result.rejections.length > 0 && (
                  <Table>
                    <thead><tr><Th className="w-16">Row</Th><Th>Reason</Th><Th>Detail</Th></tr></thead>
                    <tbody>
                      {result.rejections.map((r, i) => (
                        <tr key={i}>
                          <Td className="tabular-nums">{r.row}</Td>
                          <Td><code className="text-xs">{r.reason}</code></Td>
                          <Td className="text-xs text-mutedfg">{r.detail}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                )}
                <div className="mt-4">
                  <Note>Accepted rows carry the declared provenance and the file&apos;s SHA-256.
                  The upload itself is recorded in the audit log.</Note>
                </div>
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
