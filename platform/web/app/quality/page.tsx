"use client";

import * as React from "react";
import { api, type QualityReport } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, ErrorBox, Input,
  Note, PageHeader, Spinner, Stat, Table, Td, Th, exportCsv,
} from "@/components/ui";

export default function QualityPage() {
  const [hatchery, setHatchery] = React.useState("H1");
  const [d, setD] = React.useState<QualityReport | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [loading, setLoading] = React.useState(false);

  const load = React.useCallback(async () => {
    setLoading(true); setErr(null);
    try { setD(await api<QualityReport>(`/api/v1/quality/report?hatchery_id=${encodeURIComponent(hatchery)}`)); }
    catch (e) { setErr(e); setD(null); } finally { setLoading(false); }
  }, [hatchery]);

  React.useEffect(() => { void load(); }, [load]);

  return (
    <>
      <PageHeader title="Data quality"
        lead="The deliverable while no model exists: completeness per variable, unit conflicts, duplicates and the availability lag that decides eligibility."
        actions={
          <div className="flex gap-2">
            <Input value={hatchery} onChange={(e) => setHatchery(e.target.value)}
                   className="h-9 w-36" aria-label="Hatchery" />
            <Button variant="outline" onClick={() => void load()}>Reload</Button>
          </div>} />

      {loading ? <Spinner label="Building report" />
        : err ? <ErrorBox error={err} />
        : !d ? null
        : (
          <>
            <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat label="Batches" value={d.batches} />
              <Stat label="Observations" value={d.observations} />
              <Stat label="Variables" value={d.variables.length} />
              <Stat label="Unit conflicts" value={d.unit_conflicts.length}
                    tone={d.unit_conflicts.length ? "bad" : "good"}
                    hint={d.unit_conflicts.length ? d.unit_conflicts.join(", ") : "none"} />
            </div>

            {d.observations === 0 ? (
              <div className="mt-5">
                <Empty title="No observations for this hatchery"
                       hint="Upload a CSV on the Data upload page, then return here." />
              </div>
            ) : (
              <Card className="mt-5">
                <CardHeader className="flex items-center justify-between">
                  <div><CardTitle>Per-variable completeness</CardTitle>
                    <CardDesc>A cohort complete overall can still be unusable at a decision instant that needs a specific variable.</CardDesc></div>
                  <Button size="sm" variant="outline"
                          onClick={() => exportCsv("quality.csv", d.variables as unknown as Record<string, unknown>[])}>
                    Export</Button>
                </CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Variable</Th><Th className="text-right">Rows</Th>
                      <Th className="text-right">Missing</Th><Th>Completeness</Th>
                      <Th className="text-right">Below detection</Th>
                      <Th className="text-right">Median lag (h)</Th><Th>Units</Th></tr></thead>
                    <tbody>
                      {d.variables.map((v) => (
                        <tr key={v.variable}>
                          <Td className="font-medium">{v.variable}</Td>
                          <Td className="text-right tabular-nums">{v.rows}</Td>
                          <Td className="text-right tabular-nums">{v.missing}</Td>
                          <Td>
                            <div className="flex items-center gap-2">
                              <div className="h-2 w-24 overflow-hidden rounded bg-muted">
                                <div className="h-full bg-accent"
                                     style={{ width: `${v.completeness * 100}%` }} />
                              </div>
                              <span className="tabular-nums text-xs">
                                {(v.completeness * 100).toFixed(0)}%</span>
                            </div>
                          </Td>
                          <Td className="text-right tabular-nums">{v.below_detection}</Td>
                          <Td className="text-right tabular-nums">
                            {v.median_availability_lag_hours ?? "—"}</Td>
                          <Td>{v.units.length ? v.units.join(", ") : "—"}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </CardBody>
              </Card>
            )}

            <div className="mt-5 grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader><CardTitle>Provenance mix</CardTitle></CardHeader>
                <CardBody>
                  {Object.keys(d.provenance_mix).length === 0
                    ? <p className="text-sm text-mutedfg">No rows yet.</p>
                    : <div className="flex flex-wrap gap-2">
                        {Object.entries(d.provenance_mix).map(([k, n]) => (
                          <Badge key={k} tone={k === "real" ? "good" : k === "synthetic" ? "warn" : "accent"}>
                            {k}: {n}</Badge>))}
                      </div>}
                </CardBody>
              </Card>
              <Card>
                <CardHeader><CardTitle>Notes</CardTitle></CardHeader>
                <CardBody>
                  <ul className="space-y-1.5 text-xs text-mutedfg">
                    {d.notes.map((n) => <li key={n}>· {n}</li>)}
                  </ul>
                </CardBody>
              </Card>
            </div>
          </>
        )}
      <div className="mt-5">
        <Note>Duplicate detection keys on (batch, variable, measured_at). Duplicates are listed,
        never merged.</Note>
      </div>
    </>
  );
}
