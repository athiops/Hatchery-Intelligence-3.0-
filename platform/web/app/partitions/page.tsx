"use client";

import * as React from "react";
import { api, ApiError } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, ErrorBox, Input, Label,
  Note, PageHeader, Table, Td, Th,
} from "@/components/ui";

interface Violation { batch_id: string; splits: string[] }
interface Report {
  assertion: string; clean: boolean; windows: number; batches: number;
  violations: Violation[]; remedy: string | null;
  anchored_assignment: Record<string, string>;
}

const SAMPLE = `batch_id,hatchery_id,decision_instant
B-long,H1,2026-01-02T00:00:00Z
B-long,H1,2026-01-25T00:00:00Z
B-early,H1,2026-01-03T00:00:00Z`;

function parse(csv: string) {
  const rows = csv.trim().split(/\r?\n/).filter((l) => l.trim() !== "");
  if (rows.length < 2) throw new Error("Needs a header row and at least one window.");
  const head = rows[0].split(",").map((h) => h.trim());
  for (const need of ["batch_id", "hatchery_id", "decision_instant"]) {
    if (!head.includes(need)) throw new Error(`Missing column: ${need}`);
  }
  return rows.slice(1).map((line, i) => {
    const cells = line.split(",").map((c) => c.trim());
    if (cells.length !== head.length) {
      throw new Error(`Row ${i + 2} has ${cells.length} cells, expected ${head.length}.`);
    }
    return Object.fromEntries(head.map((h, j) => [h, cells[j]]));
  });
}

export default function PartitionsPage() {
  const [cut, setCut] = React.useState("2026-01-20T00:00");
  const [gap, setGap] = React.useState("7");
  const [csv, setCsv] = React.useState(SAMPLE);
  const [report, setReport] = React.useState<Report | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  async function check() {
    setBusy(true); setError(null); setReport(null);
    try {
      const windows = parse(csv);
      const body = {
        cut: new Date(cut).toISOString(),
        gap_days: Number(gap),
        held_out_sites: [],
        windows,
      };
      setReport(await api<Report>("/api/v1/eligibility/check-partition",
        { method: "POST", body: JSON.stringify(body) }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : (e as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <PageHeader
        title="Partition check"
        lead="Assertion L11 — no batch may contribute to more than one partition"
      />

      <Note>
        A site-and-time split assigns each decision window on its own, so a batch whose
        production cycle crosses the cut can land in the training partition and the
        evaluation partition at once. Those windows share the batch&apos;s history, its tank
        and its operators, so information crosses the cut through the batch even though
        every window on its own respects the temporal contract. The gap band narrows this
        and does not close it: a batch longer than the gap still spans it.
      </Note>

      <Card>
        <CardHeader>
          <CardTitle>Proposed split</CardTitle>
          <CardDesc>
            Paste the decision windows you intend to partition. Nothing is stored and no
            model is trained; this reports whether the split is sound.
          </CardDesc>
        </CardHeader>
        <CardBody>
          <div className="grid gap-4 sm:grid-cols-2">
            <div>
              <Label htmlFor="cut">Training cut</Label>
              <Input id="cut" type="datetime-local" value={cut}
                     onChange={(e) => setCut(e.target.value)} />
            </div>
            <div>
              <Label htmlFor="gap">Gap band (days)</Label>
              <Input id="gap" type="number" min="0" value={gap}
                     onChange={(e) => setGap(e.target.value)} />
            </div>
          </div>
          <div className="mt-4">
            <Label htmlFor="csv">Decision windows (CSV)</Label>
            <textarea
              id="csv" rows={8} value={csv} onChange={(e) => setCsv(e.target.value)}
              spellCheck={false}
              className="mt-1 w-full rounded border border-slate-300 bg-white p-2 font-mono text-xs
                         text-slate-800 focus:border-slate-500 focus:outline-none"
            />
          </div>
          <div className="mt-4">
            <Button onClick={check} disabled={busy}>
              {busy ? "Checking…" : "Check this split"}
            </Button>
          </div>
          {error && <ErrorBox error={error} />}
        </CardBody>
      </Card>

      {report && (
        <Card className="mt-6">
          <CardHeader>
            <CardTitle>
              {report.clean ? "No batch spans the cut" : "This split is not sound"}{" "}
              <Badge tone={report.clean ? "good" : "warn"}>
                {report.clean ? "L11 satisfied" : "L11 violated"}
              </Badge>
            </CardTitle>
            <CardDesc>
              {report.windows} window{report.windows === 1 ? "" : "s"} across{" "}
              {report.batches} batch{report.batches === 1 ? "" : "es"}.
            </CardDesc>
          </CardHeader>
          <CardBody>
            {report.clean ? (
              <p className="text-sm text-slate-600">
                Every batch falls entirely inside one partition. This says nothing about
                whether the split is large enough, only that no batch crosses it.
              </p>
            ) : (
              <>
                <Table>
                  <thead>
                    <tr><Th>Batch</Th><Th>Partitions it would land in</Th></tr>
                  </thead>
                  <tbody>
                    {report.violations.map((v) => (
                      <tr key={v.batch_id}>
                        <Td className="font-mono">{v.batch_id}</Td>
                        <Td>{v.splits.join(" and ")}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                <p className="mt-4 text-sm text-slate-600">{report.remedy}</p>
                <Table className="mt-3">
                  <thead>
                    <tr><Th>Batch</Th><Th>Partition if anchored on its earliest window</Th></tr>
                  </thead>
                  <tbody>
                    {Object.entries(report.anchored_assignment).map(([b, sp]) => (
                      <tr key={b}>
                        <Td className="font-mono">{b}</Td><Td>{sp}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
                <p className="mt-3 text-xs text-slate-500">
                  This assignment is shown, not applied. Which records train a model
                  changes what the model learns, so it is a choice to be recorded rather
                  than a correction to be made silently.
                </p>
              </>
            )}
          </CardBody>
        </Card>
      )}
    </>
  );
}
