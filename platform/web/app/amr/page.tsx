"use client";

import * as React from "react";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, Input, Note,
  PageHeader, ProvenanceBadge, Stat, Table, Td, Th, exportCsv,
} from "@/components/ui";

interface Ha {
  extraction: { isolates: number; agents: string[]; antimicrobial_classes: string[];
    isolate_agent_rows: number; unmapped_header_columns: string[]; limitations: string[];
    source_doi: string; source_file: string };
  validation: { checks: { claim: string; published: number; extracted: number; match: boolean }[];
    passed: number; total: number; note: string };
  mdr: Record<string, { isolates: number; mdr: number; mdr_pct: number;
    class_count_distribution: Record<string, number> }>;
  interpretation: string;
}
interface Isolates {
  count: number;
  isolates: { isolate_id: string; agents_tested: number; classes_tested: number;
    classes_resistant: number; classes_non_susceptible: number;
    mdr_resistant_only: boolean; mdr_resistant_or_intermediate: boolean }[];
}

export default function AmrPage() {
  const ha = useApi<Ha>("/api/v1/research/ha2023");
  const iso = useApi<Isolates>("/api/v1/research/ha2023/isolates");
  const [q, setQ] = React.useState("");

  return (
    <>
      <PageHeader title="AMR / MDR analysis"
        lead="Isolate-level susceptibility from a published study. MDR is computed on read from the agent-to-class mapping, never stored, so a breakpoint revision re-derives it." />

      <Async state={ha} label="Loading extraction">
        {(d) => (
          <>
            <Note tone="accent">
              <div className="flex flex-wrap items-center gap-2">
                <ProvenanceBadge value="imported_published" />
                <span>
                  Ha et al. 2023, DOI {d.extraction.source_doi}, file <code>{d.extraction.source_file}</code>.
                </span>
              </div>
              <p className="mt-2">{d.interpretation}</p>
            </Note>

            <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
              <Stat label="Isolates" value={d.extraction.isolates} />
              <Stat label="Isolate–agent rows" value={d.extraction.isolate_agent_rows}
                    hint={`${d.extraction.agents.length} agents, ${d.extraction.antimicrobial_classes.length} classes`} />
              <Stat label="MDR (resistant only)" tone="bad"
                    value={`${d.mdr.resistant_only.mdr}/${d.mdr.resistant_only.isolates}`}
                    hint={`${d.mdr.resistant_only.mdr_pct}%`} />
              <Stat label="MDR (resistant or intermediate)" tone="bad"
                    value={`${d.mdr.resistant_or_intermediate.mdr}/${d.mdr.resistant_or_intermediate.isolates}`}
                    hint="both conventions always reported" />
            </div>

            <div className="mt-5 grid gap-5 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Validation against the published abstract</CardTitle>
                  <CardDesc>{d.validation.passed} of {d.validation.total} figures reproduce. Discrepancies are shown, not adjusted away.</CardDesc>
                </CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Claim</Th><Th className="text-right">Published</Th>
                      <Th className="text-right">Extracted</Th><Th /></tr></thead>
                    <tbody>
                      {d.validation.checks.map((c) => (
                        <tr key={c.claim} className={c.match ? "" : "bg-warn/5"}>
                          <Td>{c.claim}</Td>
                          <Td className="text-right tabular-nums">{c.published}</Td>
                          <Td className="text-right tabular-nums">{c.extracted}</Td>
                          <Td><Badge tone={c.match ? "good" : "warn"}>
                            {c.match ? "match" : "unresolved"}</Badge></Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  <p className="mt-3 text-xs text-mutedfg">{d.validation.note}</p>
                </CardBody>
              </Card>

              <Card>
                <CardHeader>
                  <CardTitle>Classes resisted per isolate</CardTitle>
                  <CardDesc>MDR threshold is three classes (Magnusson et al. 2012).</CardDesc>
                </CardHeader>
                <CardBody>
                  {Object.entries(d.mdr).map(([rule, m]) => (
                    <div key={rule} className="mb-4 last:mb-0">
                      <p className="mb-1.5 text-xs font-medium">{rule.replace(/_/g, " ")}</p>
                      <div className="space-y-1">
                        {Object.entries(m.class_count_distribution).map(([classes, n]) => (
                          <div key={classes} className="flex items-center gap-2">
                            <span className="w-16 text-xs text-mutedfg">{classes} classes</span>
                            <div className="h-3.5 rounded bg-accent/70"
                                 style={{ width: `${(n / m.isolates) * 220}px` }} />
                            <span className="text-xs tabular-nums text-mutedfg">{n}</span>
                          </div>
                        ))}
                      </div>
                    </div>
                  ))}
                  <Note>
                    In the project&apos;s Ecuador data this rule choice doubled the count meeting a
                    three-agent threshold. Here it changes no classification, because every isolate
                    already resists three or more classes. The sensitivity analysis is load-bearing
                    in one dataset and inert in the other.
                  </Note>
                </CardBody>
              </Card>
            </div>

            <Card className="mt-5">
              <CardHeader className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle>Isolates</CardTitle>
                  <CardDesc>Filter by identifier. Export carries provenance.</CardDesc>
                </div>
                <div className="flex gap-2">
                  <Input value={q} onChange={(e) => setQ(e.target.value)}
                         placeholder="Filter isolates" className="h-8 w-44 text-xs" />
                  <Button size="sm" variant="outline" onClick={() => iso.data &&
                    exportCsv("ha2023_isolates.csv",
                      iso.data.isolates.map((r) => ({ ...r, provenance: "imported_published",
                        source_doi: "10.1111/jwas.12945" })))}>Export CSV</Button>
                </div>
              </CardHeader>
              <CardBody>
                <Async state={iso} label="Loading isolates">
                  {(d2) => {
                    const rows = d2.isolates.filter((r) =>
                      r.isolate_id.toLowerCase().includes(q.toLowerCase()));
                    if (!rows.length) return <Empty title="No isolates match that filter" />;
                    return (
                      <Table>
                        <thead><tr>
                          <Th>Isolate</Th><Th className="text-right">Agents</Th>
                          <Th className="text-right">Classes tested</Th>
                          <Th className="text-right">Classes resistant</Th>
                          <Th className="text-right">Classes non-susceptible</Th>
                          <Th>MDR (R)</Th><Th>MDR (R+I)</Th><Th>Provenance</Th>
                        </tr></thead>
                        <tbody>
                          {rows.map((r) => (
                            <tr key={r.isolate_id}>
                              <Td className="font-medium">{r.isolate_id}</Td>
                              <Td className="text-right tabular-nums">{r.agents_tested}</Td>
                              <Td className="text-right tabular-nums">{r.classes_tested}</Td>
                              <Td className="text-right tabular-nums">{r.classes_resistant}</Td>
                              <Td className="text-right tabular-nums">{r.classes_non_susceptible}</Td>
                              <Td><Badge tone={r.mdr_resistant_only ? "bad" : "good"}>
                                {r.mdr_resistant_only ? "MDR" : "no"}</Badge></Td>
                              <Td><Badge tone={r.mdr_resistant_or_intermediate ? "bad" : "good"}>
                                {r.mdr_resistant_or_intermediate ? "MDR" : "no"}</Badge></Td>
                              <Td><ProvenanceBadge value="imported_published" /></Td>
                            </tr>
                          ))}
                        </tbody>
                      </Table>
                    );
                  }}
                </Async>
              </CardBody>
            </Card>

            <Card className="mt-5">
              <CardHeader><CardTitle>Limitations</CardTitle>
                <CardDesc>Carried from the extraction, shown wherever this dataset is.</CardDesc></CardHeader>
              <CardBody>
                <ul className="space-y-1.5 text-sm text-mutedfg">
                  {d.extraction.limitations.map((l) => <li key={l}>· {l}</li>)}
                  <li>· 34 isolates is a small sample; it establishes no hatchery-wide or
                    aquaculture-wide MDR prevalence.</li>
                </ul>
              </CardBody>
            </Card>
          </>
        )}
      </Async>
    </>
  );
}
