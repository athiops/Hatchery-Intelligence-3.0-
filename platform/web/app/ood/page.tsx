"use client";

import * as React from "react";
import {
  Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis,
} from "recharts";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader,
  Select, Table, Td, Th, exportCsv,
} from "@/components/ui";

interface Ood {
  design: Record<string, unknown> & { seeds: number; strengths: number[];
    operating_point: string; expected_false_alarm_at_threshold: number };
  results: { detector: string; shift: string; strength: number; benign: boolean;
    auroc_median: number; auroc_iqr: [number, number]; flag_rate_median: number }[];
  limitations: string[];
  scope: string;
}

export default function OodPage() {
  const ood = useApi<Ood>("/api/v1/research/ood");
  const [strength, setStrength] = React.useState("1");

  return (
    <>
      <PageHeader title="Out-of-distribution research"
        lead="Detector comparison under controlled synthetic shift. The question is not whether a detector sees difference, but whether the difference it sees would matter." />

      <Async state={ood} label="Loading OOD experiment">
        {(d) => {
          const rows = d.results.filter((r) => r.strength === Number(strength));
          const shifts = [...new Set(rows.map((r) => r.shift))];
          const detectors = [...new Set(rows.map((r) => r.detector))];
          const chart = shifts.map((s) => {
            const rec: Record<string, string | number> = { shift: s.replace(/_/g, " ") };
            detectors.forEach((det) => {
              rec[det] = rows.find((r) => r.shift === s && r.detector === det)?.auroc_median ?? 0;
            });
            return rec;
          });
          const benignFlag = rows.find((r) => r.detector === "mahalanobis" && r.benign);

          return (
            <>
              <Note tone="warn">
                <Badge tone="warn">{d.scope}</Badge>{" "}
                All data here is synthetic. Nothing in this experiment demonstrates performance on
                real hatchery data.
              </Note>

              <div className="mt-5 flex flex-wrap items-end justify-between gap-3">
                <div className="w-48">
                  <label className="mb-1.5 block text-xs font-medium" htmlFor="s">Shift strength</label>
                  <Select id="s" value={strength} onChange={(e) => setStrength(e.target.value)}>
                    {d.design.strengths.map((v) => (
                      <option key={v} value={String(v)}>{v} SD</option>
                    ))}
                  </Select>
                </div>
                <Button size="sm" variant="outline"
                        onClick={() => exportCsv("ood_results.csv", d.results)}>Export CSV</Button>
              </div>

              <Card className="mt-4">
                <CardHeader>
                  <CardTitle>Median AUROC by shift type</CardTitle>
                  <CardDesc>
                    {d.design.seeds} seeds. 0.5 is chance. The seasonal shift is benign and should
                    ideally not be detected at all.
                  </CardDesc>
                </CardHeader>
                <CardBody>
                  <div className="h-80 w-full">
                    <ResponsiveContainer>
                      <BarChart data={chart} margin={{ left: 4, right: 8, top: 8, bottom: 56 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e8edf3" vertical={false} />
                        <XAxis dataKey="shift" angle={-28} textAnchor="end" height={70}
                               tick={{ fontSize: 11, fill: "#64748b" }} />
                        <YAxis domain={[0.4, 1]} tick={{ fontSize: 11, fill: "#64748b" }}
                               label={{ value: "AUROC", angle: -90, position: "insideLeft",
                                        style: { fontSize: 11, fill: "#64748b" } }} />
                        <Tooltip contentStyle={{ fontSize: 12 }} />
                        <Legend wrapperStyle={{ fontSize: 11 }} />
                        {detectors.map((det, i) => (
                          <Bar key={det} dataKey={det}
                               fill={["#2563eb", "#64748b", "#94a3b8", "#cbd5e1"][i % 4]} />
                        ))}
                      </BarChart>
                    </ResponsiveContainer>
                  </div>
                </CardBody>
              </Card>

              <div className="mt-5 grid gap-5 lg:grid-cols-2">
                <Card className="border-warn/40">
                  <CardHeader><CardTitle>Negative result 1 — subtle shifts are nearly invisible</CardTitle></CardHeader>
                  <CardBody>
                    <p className="text-sm text-mutedfg">
                      A single drifting variable, a broken correlation structure with marginals
                      preserved, and a coarsened sensor all sit close to chance for every detector
                      tested. The univariate range check is at chance on correlation break by
                      construction, and the multivariate detectors barely beat it.
                    </p>
                  </CardBody>
                </Card>
                <Card className="border-warn/40">
                  <CardHeader><CardTitle>Negative result 2 — the best detector over-fires</CardTitle></CardHeader>
                  <CardBody>
                    <p className="text-sm text-mutedfg">
                      Mahalanobis flags{" "}
                      <strong className="text-fg">
                        {benignFlag ? `${(benignFlag.flag_rate_median * 100).toFixed(0)}%` : "—"}
                      </strong>{" "}
                      of benign seasonal variation against a nominal{" "}
                      {(d.design.expected_false_alarm_at_threshold * 100).toFixed(0)}%. A season of
                      reference data must sit inside the training distribution before any threshold
                      is set, and per-site recalibration may beat detection.
                    </p>
                  </CardBody>
                </Card>
              </div>

              <Card className="mt-5">
                <CardHeader><CardTitle>Full results</CardTitle>
                  <CardDesc>{d.design.operating_point}.</CardDesc></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr>
                      <Th>Detector</Th><Th>Shift</Th><Th className="text-right">AUROC</Th>
                      <Th className="text-right">IQR</Th><Th className="text-right">Flag rate</Th><Th />
                    </tr></thead>
                    <tbody>
                      {rows.map((r) => (
                        <tr key={`${r.detector}-${r.shift}`} className={r.benign ? "bg-warn/5" : ""}>
                          <Td>{r.detector.replace(/_/g, " ")}</Td>
                          <Td>{r.shift.replace(/_/g, " ")}</Td>
                          <Td className="text-right tabular-nums">{r.auroc_median.toFixed(3)}</Td>
                          <Td className="text-right tabular-nums text-mutedfg">
                            {r.auroc_iqr[0].toFixed(2)}–{r.auroc_iqr[1].toFixed(2)}</Td>
                          <Td className="text-right tabular-nums">{r.flag_rate_median.toFixed(3)}</Td>
                          <Td>{r.benign && <Badge tone="warn">benign — should not fire</Badge>}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader><CardTitle>Limitations</CardTitle></CardHeader>
                <CardBody>
                  <ul className="space-y-1.5 text-sm text-mutedfg">
                    {d.limitations.map((l) => <li key={l}>· {l}</li>)}
                  </ul>
                </CardBody>
              </Card>
            </>
          );
        }}
      </Async>
    </>
  );
}
