"use client";

import * as React from "react";
import Link from "next/link";
import { API_BASE, api, principal, type QualityReport } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Input, Note, PageHeader,
} from "@/components/ui";

const REPORTS = [
  { key: "quality", title: "Data quality report",
    body: "Completeness per variable, unit conflicts, duplicates, availability lag and the provenance mix for one hatchery. This is the deliverable a partner receives while no model exists.",
    path: "/quality" },
  { key: "eligibility", title: "Eligibility summary",
    body: "How many decision opportunities would be admissible, and which assertion excluded each one. Produced per cohort, from the same engine the API uses.",
    path: "/eligibility" },
  { key: "amr", title: "Resistance phenotype report",
    body: "The 34 published isolates, both MDR conventions, the two unresolved extraction discrepancies, and the limits on what 34 isolates can establish.",
    path: "/amr" },
  { key: "benchmark", title: "Survival benchmark",
    body: "Version 1 reproduced exactly, then corrected with a trend-aware baseline, the treatment covariate and clustered uncertainty.",
    path: "/benchmark" },
];

export default function ReportsPage() {
  const [hatchery, setHatchery] = React.useState("H1");
  const [busy, setBusy] = React.useState<string | null>(null);
  const [msg, setMsg] = React.useState<string | null>(null);

  async function downloadQuality() {
    setBusy("quality"); setMsg(null);
    try {
      const d = await api<QualityReport>(
        `/api/v1/quality/report?hatchery_id=${encodeURIComponent(hatchery)}`);
      const blob = new Blob([JSON.stringify(d, null, 2)], { type: "application/json" });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url; a.download = `quality_${hatchery}.json`; a.click();
      URL.revokeObjectURL(url);
    } catch (e) {
      setMsg(e instanceof Error ? e.message : String(e));
    } finally { setBusy(null); }
  }

  const p = principal();

  return (
    <>
      <PageHeader title="Reports"
        lead="Each report is generated from live data at the moment you ask for it. None is cached, and none is produced from a figure typed into a template." />

      <Note tone="warn">
        No report states a vibriosis prediction, a hatchery-wide MDR prevalence or a treatment
        recommendation. Those claims have no evidence behind them, so no report makes them.
      </Note>

      <div className="mt-5 flex items-end gap-2">
        <div><label className="mb-1.5 block text-xs font-medium" htmlFor="h">Hatchery</label>
          <Input id="h" value={hatchery} onChange={(e) => setHatchery(e.target.value)}
                 className="w-40" /></div>
        <Button variant="outline" onClick={downloadQuality} disabled={busy === "quality" || !p}>
          {busy === "quality" ? "Generating…" : "Download quality JSON"}</Button>
      </div>
      {msg && <p className="mt-2 text-xs text-bad">{msg}</p>}
      {!p && <p className="mt-2 text-xs text-mutedfg">Sign in to generate a report.</p>}

      <div className="mt-5 grid gap-5 md:grid-cols-2">
        {REPORTS.map((r) => (
          <Card key={r.key}>
            <CardHeader><CardTitle>{r.title}</CardTitle></CardHeader>
            <CardBody>
              <p className="text-sm text-mutedfg">{r.body}</p>
              <Link href={r.path}
                    className="mt-3 inline-block text-xs font-medium text-accent hover:underline">
                Open →</Link>
            </CardBody>
          </Card>
        ))}
      </div>

      <Card className="mt-5">
        <CardHeader><CardTitle>Machine-readable endpoints</CardTitle>
          <CardDesc>The same data the pages read. Base: <code className="text-xs">{API_BASE}</code></CardDesc></CardHeader>
        <CardBody>
          <div className="space-y-1.5 font-mono text-xs">
            {["/api/v1/quality/report?hatchery_id=…", "/api/v1/amr/mdr-summary?hatchery_id=…",
              "/api/v1/research/ha2023", "/api/v1/research/ood",
              "/api/v1/research/benchmark", "/api/v1/research/seed-sweep",
              "/api/v1/research/experiments", "/api/v1/audit/events"].map((e) => (
              <div key={e} className="flex items-center gap-2">
                <Badge tone="neutral">GET</Badge><span className="text-mutedfg">{e}</span>
              </div>
            ))}
          </div>
        </CardBody>
      </Card>
    </>
  );
}
