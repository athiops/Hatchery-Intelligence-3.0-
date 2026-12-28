"use client";

import {
  CartesianGrid, ErrorBar, ReferenceLine, ResponsiveContainer, Scatter, ScatterChart,
  Tooltip, XAxis, YAxis,
} from "recharts";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Table, Td, Th,
} from "@/components/ui";

interface Sweep {
  n_seeds: number; scope: string; version_1_seed: number; conclusion: string;
  metrics: Record<string, { mean: number; sd: number; "p2.5": number; median: number;
    "p97.5": number; version_1_reported: number; percentile_of_seed_217: number;
    eligible_n_range: [number, number] }>;
  gaps: Record<string, { version_1_apparent_gap: number; mean: number; sd: number;
    "p2.5": number; "p97.5": number; percentile_of_version_1: number;
    fraction_of_seeds_with_gap_le_zero: number }>;
}

export default function SimulationPage() {
  const s = useApi<Sweep>("/api/v1/research/seed-sweep");
  return (
    <>
      <PageHeader title="Seed sweep"
        lead="Version 1 reported four AUC values from a single seed. Running the identical pipeline over a thousand seeds shows where that seed sits in its own distribution." />
      <Async state={s} label="Loading sweep">
        {(d) => {
          const chart = Object.entries(d.metrics).map(([k, m]) => ({
            name: k.replace(/_auc$/, "").replace(/_/g, " "),
            mean: m.mean, err: [m.mean - m["p2.5"], m["p97.5"] - m.mean] as [number, number],
            v1: m.version_1_reported,
          }));
          return (
            <>
              <Note tone="warn">
                <Badge tone="warn">{d.scope}</Badge> Features are four standard normals and the
                generating coefficients are arbitrary. These numbers measure whether a logistic
                model can recover a logistic process, and say nothing about vibriosis.
              </Note>

              <Card className="mt-5">
                <CardHeader>
                  <CardTitle>AUC distribution over {d.n_seeds.toLocaleString()} seeds</CardTitle>
                  <CardDesc>Bars are the 95% range; the blue point is the mean, the amber point is seed {d.version_1_seed}.</CardDesc>
                </CardHeader>
                <CardBody>
                  <div className="h-72 w-full">
                    <ResponsiveContainer>
                      <ScatterChart margin={{ left: 16, right: 24, top: 8, bottom: 42 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e8edf3" />
                        <XAxis dataKey="name" type="category" allowDuplicatedCategory={false}
                               angle={-18} textAnchor="end" height={56}
                               tick={{ fontSize: 11, fill: "#64748b" }} />
                        <YAxis domain={[0.6, 0.82]} tick={{ fontSize: 11, fill: "#64748b" }}
                               label={{ value: "AUC", angle: -90, position: "insideLeft",
                                        style: { fontSize: 11, fill: "#64748b" } }} />
                        <Tooltip contentStyle={{ fontSize: 12 }} />
                        <ReferenceLine y={0.5} stroke="#cbd5e1" strokeDasharray="4 4" />
                        <Scatter data={chart} dataKey="mean" fill="#2563eb" name="mean over seeds">
                          <ErrorBar dataKey="err" width={6} strokeWidth={1.5} stroke="#94a3b8" />
                        </Scatter>
                        <Scatter data={chart} dataKey="v1" fill="#d97706" name={`seed ${d.version_1_seed}`} />
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader><CardTitle>Where the reported seed sits</CardTitle></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Metric</Th><Th className="text-right">V1 reported</Th>
                      <Th className="text-right">Mean</Th><Th className="text-right">SD</Th>
                      <Th>95% range</Th><Th className="text-right">Percentile of V1</Th></tr></thead>
                    <tbody>
                      {Object.entries(d.metrics).map(([k, m]) => (
                        <tr key={k}>
                          <Td>{k.replace(/_/g, " ")}</Td>
                          <Td className="text-right tabular-nums">{m.version_1_reported.toFixed(4)}</Td>
                          <Td className="text-right tabular-nums">{m.mean.toFixed(4)}</Td>
                          <Td className="text-right tabular-nums">{m.sd.toFixed(4)}</Td>
                          <Td className="tabular-nums text-mutedfg">
                            [{m["p2.5"].toFixed(3)}, {m["p97.5"].toFixed(3)}]</Td>
                          <Td className="text-right">
                            <Badge tone={m.percentile_of_seed_217 > 90 || m.percentile_of_seed_217 < 10 ? "warn" : "neutral"}>
                              {m.percentile_of_seed_217.toFixed(1)}%</Badge></Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </CardBody>
              </Card>

              <Card className="mt-5 border-warn/40">
                <CardHeader>
                  <CardTitle>The apparent site-transfer gap is noise</CardTitle>
                  <CardDesc>later AUC minus held-site AUC, by endpoint</CardDesc>
                </CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Endpoint</Th><Th className="text-right">V1 gap</Th>
                      <Th className="text-right">Mean gap</Th><Th>95% range</Th>
                      <Th className="text-right">V1 percentile</Th>
                      <Th className="text-right">P(gap ≤ 0)</Th></tr></thead>
                    <tbody>
                      {Object.entries(d.gaps).map(([ep, g]) => (
                        <tr key={ep}>
                          <Td>{ep}</Td>
                          <Td className="text-right tabular-nums text-warn">
                            {g.version_1_apparent_gap > 0 ? "+" : ""}{g.version_1_apparent_gap.toFixed(4)}</Td>
                          <Td className="text-right tabular-nums font-medium">
                            {g.mean > 0 ? "+" : ""}{g.mean.toFixed(4)}</Td>
                          <Td className="tabular-nums text-mutedfg">
                            [{g["p2.5"].toFixed(3)}, {g["p97.5"].toFixed(3)}]</Td>
                          <Td className="text-right"><Badge tone="warn">
                            {g.percentile_of_version_1.toFixed(1)}%</Badge></Td>
                          <Td className="text-right tabular-nums">
                            {g.fraction_of_seeds_with_gap_le_zero.toFixed(3)}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  <p className="mt-3 text-sm text-mutedfg">{d.conclusion}</p>
                </CardBody>
              </Card>
            </>
          );
        }}
      </Async>
    </>
  );
}
