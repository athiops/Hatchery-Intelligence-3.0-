"use client";

import {
  Bar, BarChart, CartesianGrid, Cell, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Stat, Table, Td, Th,
} from "@/components/ui";

interface Bench {
  summary: Record<string, { macro_mae_pp: number; pooled_mae_pp: number; mean_bias_pp: number;
    n: number; mae_by_regime: Record<string, number> }>;
  per_tank_macro_mae: Record<string, Record<string, number>>;
  comparisons: Record<string, { diff_pp: number; ci95: [number, number];
    bootstrap_p: number; tanks_favouring_first: string; exact_sign_p: number }>;
  clusters: number;
  note: string;
  version_1_reproduction: { eligible_cases: number; paired_windows: number;
    baseline_only_windows: number; reproduced: boolean;
    v1_reported: Record<string, number> };
}

export default function BenchmarkPage() {
  const b = useApi<Bench>("/api/v1/research/benchmark");
  return (
    <>
      <PageHeader title="Benchmark correction"
        lead="Version 1's six-tank survival benchmark, reproduced exactly and then corrected with a trend-aware baseline, the recorded treatment covariate, and clustered uncertainty." />
      <Async state={b} label="Loading benchmark">
        {(d) => {
          const models = Object.entries(d.summary).sort((a, c) => a[1].macro_mae_pp - c[1].macro_mae_pp);
          const chart = models.map(([m, s]) => ({ model: m.replace(/_/g, " "), mae: s.macro_mae_pp }));
          const v1 = d.version_1_reproduction;
          return (
            <>
              <Note tone={v1.reproduced ? "accent" : "warn"}>
                <strong>Version 1 reproduced exactly: {v1.reproduced ? "yes" : "no"}.</strong>{" "}
                {v1.eligible_cases} eligible windows, {v1.paired_windows} paired,{" "}
                {v1.baseline_only_windows} baseline-only. Persistence{" "}
                {v1.v1_reported.persistence_macro_mae} pp and ridge {v1.v1_reported.ridge_macro_mae} pp
                as originally reported. The correction is visibly a correction, not a different experiment.
              </Note>

              <div className="mt-5 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
                {models.map(([m, s], i) => (
                  <Stat key={m} label={m.replace(/_/g, " ")} value={`${s.macro_mae_pp.toFixed(2)} pp`}
                        tone={i === 0 ? "good" : undefined}
                        hint={`bias ${s.mean_bias_pp > 0 ? "+" : ""}${s.mean_bias_pp.toFixed(2)} pp`} />
                ))}
              </div>

              <div className="mt-5 grid gap-5 lg:grid-cols-2">
                <Card>
                  <CardHeader><CardTitle>Macro MAE by model</CardTitle>
                    <CardDesc>Lower is better. Percentage points of survival.</CardDesc></CardHeader>
                  <CardBody>
                    <div className="h-72 w-full">
                      <ResponsiveContainer>
                        <BarChart data={chart} layout="vertical" margin={{ left: 100, right: 24 }}>
                          <CartesianGrid strokeDasharray="3 3" stroke="#e8edf3" horizontal={false} />
                          <XAxis type="number" tick={{ fontSize: 11, fill: "#64748b" }} />
                          <YAxis type="category" dataKey="model" width={130}
                                 tick={{ fontSize: 11, fill: "#64748b" }} />
                          <Tooltip contentStyle={{ fontSize: 12 }} />
                          <Bar dataKey="mae">
                            {chart.map((_, i) => (
                              <Cell key={i} fill={i === 0 ? "#16a34a" : "#94a3b8"} />
                            ))}
                          </Bar>
                        </BarChart>
                      </ResponsiveContainer>
                    </div>
                  </CardBody>
                </Card>

                <Card>
                  <CardHeader><CardTitle>Error by treatment regime</CardTitle>
                    <CardDesc>The six tanks are two experiments, which is what drives the result.</CardDesc></CardHeader>
                  <CardBody>
                    <Table>
                      <thead><tr><Th>Model</Th><Th className="text-right">With antibiotic</Th>
                        <Th className="text-right">Without</Th><Th className="text-right">Gap</Th></tr></thead>
                      <tbody>
                        {models.map(([m, s]) => {
                          const w = s.mae_by_regime.with_antibiotic, wo = s.mae_by_regime.without_antibiotic;
                          return (
                            <tr key={m}>
                              <Td>{m.replace(/_/g, " ")}</Td>
                              <Td className="text-right tabular-nums">{w.toFixed(2)}</Td>
                              <Td className="text-right tabular-nums">{wo.toFixed(2)}</Td>
                              <Td className="text-right tabular-nums">
                                <Badge tone={Math.abs(wo - w) > 5 ? "bad" : "good"}>
                                  {(wo - w).toFixed(2)}</Badge></Td>
                            </tr>
                          );
                        })}
                      </tbody>
                    </Table>
                  </CardBody>
                </Card>
              </div>

              <Card className="mt-5">
                <CardHeader><CardTitle>Model comparisons</CardTitle>
                  <CardDesc>Cluster bootstrap over {d.clusters} tanks, plus an exact sign test.</CardDesc></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Comparison</Th><Th className="text-right">Diff (pp)</Th>
                      <Th>95% CI</Th><Th>Tanks</Th><Th className="text-right">Sign p</Th><Th /></tr></thead>
                    <tbody>
                      {Object.entries(d.comparisons).map(([k, c]) => {
                        const decisive = c.ci95[0] * c.ci95[1] > 0;
                        return (
                          <tr key={k}>
                            <Td>{k.replace(/_/g, " ")}</Td>
                            <Td className="text-right tabular-nums">{c.diff_pp.toFixed(3)}</Td>
                            <Td className="tabular-nums text-mutedfg">
                              [{c.ci95[0].toFixed(2)}, {c.ci95[1].toFixed(2)}]</Td>
                            <Td className="tabular-nums">{c.tanks_favouring_first}</Td>
                            <Td className="text-right tabular-nums">{c.exact_sign_p.toFixed(3)}</Td>
                            <Td><Badge tone={decisive ? "good" : "warn"}>
                              {decisive ? "distinguishable" : "cannot be distinguished"}</Badge></Td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </Table>
                  <p className="mt-3 text-xs text-mutedfg">{d.note}</p>
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader><CardTitle>Per-tank macro MAE</CardTitle></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Tank</Th>
                      {models.map(([m]) => <Th key={m} className="text-right">{m.replace(/_/g, " ")}</Th>)}
                    </tr></thead>
                    <tbody>
                      {Object.keys(d.per_tank_macro_mae[models[0][0]]).map((tank) => (
                        <tr key={tank}>
                          <Td>{tank}</Td>
                          {models.map(([m]) => (
                            <Td key={m} className="text-right tabular-nums">
                              {d.per_tank_macro_mae[m][tank].toFixed(2)}</Td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </CardBody>
              </Card>
            </>
          );
        }}
      </Async>
    </>
  );
}
