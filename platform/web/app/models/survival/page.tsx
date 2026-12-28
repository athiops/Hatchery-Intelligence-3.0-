"use client";

import * as React from "react";
import Link from "next/link";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Label, Note, PageHeader, Select,
  Table, Td, Th,
} from "@/components/ui";

interface Metrics { mae: number; r2: number }
interface Surface {
  model_id: string;
  target: string;
  is_vibriosis_model: boolean;
  stages: string[];
  treatments: string[];
  days: number[];
  predictions: Record<string, number>;
  interval_pp: [number, number];
  observed: { study: string; day: number; mean: number; min: number; max: number; n: number }[];
  sources: { id: string; doi: string; rows: number; what: string }[];
  validation: {
    task1_within_study: Record<string, Metrics>;
    task1_leave_one_study_out: Record<string, Metrics>;
    task2_label_leakage: Record<string, { accuracy: number; auc: number | null }>;
  };
  caveat: string;
}

const clamp = (v: number) => Math.max(0, Math.min(100, v));
const label = (s: string) =>
  s === "unknown" ? "not recorded in source" : s === "none" ? "none / control" : s;

/** Observed survival by day in each source, with the fitted curve. */
function Chart({ s }: { s: Surface }) {
  const W = 760, H = 260, L = 46, R = 14, T = 14, B = 34;
  const days = s.days.filter((d) => d >= 0);
  const d0 = Math.min(...days), d1 = Math.max(...days);
  const x = (d: number) => L + ((d - d0) / (d1 - d0)) * (W - L - R);
  const y = (v: number) => T + (1 - v / 110) * (H - T - B);
  const studies = Array.from(new Set(s.observed.map((o) => o.study)));
  const colour: Record<string, string> = {};
  studies.forEach((st, i) => { colour[st] = i === 0 ? "#0d5c7d" : "#9a6a1f"; });

  const curve = days.map((d) => {
    const v = s.stages
      .map((st) => s.predictions[`${d}|${st}|none`])
      .filter((p): p is number => p !== undefined);
    return v.length ? { d, v: v.reduce((a, b) => a + b, 0) / v.length } : null;
  }).filter((p): p is { d: number; v: number } => p !== null);

  return (
    <svg viewBox={`0 0 ${W} ${H}`} className="w-full" role="img"
         aria-label="Observed survival by rearing day in each source, with the fitted curve">
      {[0, 25, 50, 75, 100].map((v) => (
        <g key={v}>
          <line x1={L} y1={y(v)} x2={W - R} y2={y(v)} stroke="#e3e9ee" strokeWidth="1" />
          <text x={L - 7} y={y(v) + 4} textAnchor="end" fontSize="10" fill="#93a3b1">{v}%</text>
        </g>
      ))}
      {days.map((d) => (
        <text key={d} x={x(d)} y={H - B + 18} textAnchor="middle" fontSize="10" fill="#93a3b1">{d}</text>
      ))}
      <text x={(L + W - R) / 2} y={H - 4} textAnchor="middle" fontSize="11" fill="#5a6b7a">
        Rearing day
      </text>
      {studies.map((st) => {
        const pts = s.observed.filter((o) => o.study === st && o.day >= 0)
          .sort((a, b) => a.day - b.day);
        if (!pts.length) return null;
        const band = [
          ...pts.map((p) => `${x(p.day)},${y(p.max)}`),
          ...[...pts].reverse().map((p) => `${x(p.day)},${y(p.min)}`),
        ].join(" ");
        return (
          <g key={st}>
            <polygon points={band} fill={colour[st]} opacity="0.12" />
            <path d={pts.map((p, i) => `${i ? "L" : "M"}${x(p.day)} ${y(p.mean)}`).join(" ")}
                  fill="none" stroke={colour[st]} strokeWidth="1.8" />
            {pts.map((p) => (
              <circle key={p.day} cx={x(p.day)} cy={y(p.mean)} r="2.6" fill={colour[st]} />
            ))}
          </g>
        );
      })}
      <path d={curve.map((p, i) => `${i ? "L" : "M"}${x(p.d)} ${y(p.v)}`).join(" ")}
            fill="none" stroke="#16212b" strokeWidth="2" strokeDasharray="5 4" />
    </svg>
  );
}

export default function SurvivalModelPage() {
  const r = useApi<Surface>("/api/v1/models/survival/surface");
  const [sel, setSel] = React.useState<{ day: number; stage: string; treat: string } | null>(null);

  return (
    <>
      <PageHeader
        title="Survival candidate"
        lead="What the trained candidate predicts, and how wrong it is on a source it never saw. Shown so the second question is as easy to answer as the first."
      />
      <Async state={r} label="Loading the candidate">
        {(s) => {
          // Only combinations present in the training data are served, so the
          // opening view must be one of them rather than a plausible-looking
          // combination the candidate was never shown.
          const keys = Object.keys(s.predictions).map((k) => {
            const [d, st2, tr2] = k.split("|");
            return { day: Number(d), stage: st2, treat: tr2 };
          });
          const first = keys.find((k) => k.day >= 2) ?? keys[0];
          const cur = sel ?? first;
          const { day, stage: st, treat: tr } = cur;
          const days = s.days.filter((d) => d >= 0);
          const p = s.predictions[`${day}|${st}|${tr}`];
          const availableFor = (d: number) =>
            keys.filter((k) => k.day === d);
          const [ilo, ihi] = s.interval_pp;
          const a = s.validation.task1_leave_one_study_out;
          const best = Object.keys(a).filter((k) => k !== "mean baseline")
            .reduce((x, y) => (a[x].mae < a[y].mae ? x : y));
          const leak = s.validation.task2_label_leakage;
          const studies = Array.from(new Set(s.observed.map((o) => o.study)));

          return (
            <>
              <Note tone="warn">
                <Badge tone="warn">NOT SERVED</Badge> {s.caveat}{" "}
                <Link href="/models" className="underline">See the registry</Link>.
              </Note>

              <Card className="mt-5">
                <CardHeader>
                  <CardTitle>Try it</CardTitle>
                  <CardDesc>
                    The band is the 10th–90th percentile of leave-one-study-out residuals — the
                    error actually observed on a held-out source, not a confidence interval.
                  </CardDesc>
                </CardHeader>
                <CardBody>
                  <div className="grid gap-4 sm:grid-cols-3">
                    <div>
                      <Label htmlFor="day">
                        Rearing day <span className="tabular-nums font-semibold">{day}</span>
                      </Label>
                      <input id="day" type="range" className="w-full accent-accent"
                             min={Math.min(...days)} max={Math.max(...days)} step={1}
                             value={day}
                             onChange={(e) => {
                               const d = Number(e.target.value);
                               const opts = availableFor(d);
                               const keep = opts.find((o) => o.stage === st && o.treat === tr);
                               setSel(keep ?? opts[0] ?? { day: d, stage: st, treat: tr });
                             }} />
                    </div>
                    <div>
                      <Label htmlFor="stage">Stage</Label>
                      <Select id="stage" value={st}
                              onChange={(e) => setSel({ ...cur, stage: e.target.value })}>
                        {s.stages.map((v) => (
                          <option key={v} value={v}>
                            {label(v)}
                            {availableFor(day).some((o) => o.stage === v) ? "" : " — not at this day"}
                          </option>
                        ))}
                      </Select>
                    </div>
                    <div>
                      <Label htmlFor="treat">Treatment</Label>
                      <Select id="treat" value={tr}
                              onChange={(e) => setSel({ ...cur, treat: e.target.value })}>
                        {s.treatments.map((v) => <option key={v} value={v}>{label(v)}</option>)}
                      </Select>
                    </div>
                  </div>

                  <div className="mt-5 rounded-md border border-border bg-muted/40 px-5 py-4">
                    {p === undefined ? (
                      <>
                        <p className="text-2xl font-semibold text-mutedfg">no prediction</p>
                        <p className="mt-1 text-xs text-mutedfg">
                          No observation in the pooled corpus has this day, stage and treatment
                          together. The candidate would extrapolate, and nothing measured here
                          would tell you how badly, so no figure is shown. Of the{" "}
                          {s.days.filter((d) => d >= 0).length * s.stages.length * s.treatments.length}{" "}
                          combinations the controls can express,{" "}
                          {Object.keys(s.predictions).length} occur in the data.
                        </p>
                      </>
                    ) : (
                      <>
                        <p className="text-4xl font-semibold tabular-nums">{p.toFixed(1)}%</p>
                        <p className="mt-1 text-xs text-mutedfg">
                          80% of held-out errors fall between {clamp(p + ilo).toFixed(0)}% and{" "}
                          {clamp(p + ihi).toFixed(0)}% — a span of{" "}
                          {(clamp(p + ihi) - clamp(p + ilo)).toFixed(0)} points.
                        </p>
                        <div className="relative mt-3 h-7 overflow-hidden rounded border border-border bg-white">
                          <div className="absolute inset-y-0 bg-accent/20"
                               style={{ left: `${clamp(p + ilo)}%`,
                                        width: `${clamp(p + ihi) - clamp(p + ilo)}%` }} />
                          <div className="absolute -inset-y-0.5 w-[3px] bg-accent"
                               style={{ left: `calc(${clamp(p)}% - 1.5px)` }} />
                        </div>
                        <div className="mt-1 flex justify-between text-[10px] text-mutedfg">
                          <span>0%</span><span>50%</span><span>100%</span>
                        </div>
                      </>
                    )}
                  </div>

                  {p !== undefined && (
                    <Note tone="warn">
                      On a hatchery that contributed no training data this candidate&apos;s typical
                      error is {a[best].mae.toFixed(0)} percentage points and it explains{" "}
                      {(a[best].r2 * 100).toFixed(0)}% of the variance. Treat the figure above as an
                      illustration of the candidate&apos;s behaviour, not as a forecast for a tank.
                    </Note>
                  )}
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader>
                  <CardTitle>What the data looks like</CardTitle>
                  <CardDesc>
                    Per-day means with the full observed range as a band, and the fitted curve
                    dashed. The sources agree to about day six, then separate in direction.
                  </CardDesc>
                </CardHeader>
                <CardBody>
                  <Chart s={s} />
                  <div className="mt-2 flex flex-wrap gap-4 text-xs text-mutedfg">
                    {studies.map((x, i) => (
                      <span key={x} className="flex items-center gap-1.5">
                        <i className="inline-block h-2.5 w-2.5 rounded-sm"
                           style={{ background: i === 0 ? "#0d5c7d" : "#9a6a1f" }} />
                        {x}
                      </span>
                    ))}
                    <span className="flex items-center gap-1.5">
                      <i className="inline-block h-2.5 w-2.5 rounded-sm bg-fg" />
                      fitted candidate
                    </span>
                  </div>
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader>
                  <CardTitle>The 95% accuracy that is not reported as a result</CardTitle>
                  <CardDesc>
                    One source publishes a health label. Predicting it from survival looks
                    excellent and means nothing.
                  </CardDesc>
                </CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Model</Th><Th className="text-right">Accuracy</Th>
                      <Th className="text-right">AUC</Th></tr></thead>
                    <tbody>
                      {Object.entries(leak).map(([k, v]) => (
                        <tr key={k}>
                          <Td>{k}</Td>
                          <Td className="text-right tabular-nums">{v.accuracy.toFixed(3)}</Td>
                          <Td className="text-right tabular-nums">
                            {v.auc === null ? "—" : v.auc.toFixed(3)}
                          </Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                  <Note tone="warn">
                    The source states that the label was assigned by applying a day-specific
                    threshold to the same survival percentage used here as the predictor. The
                    model recovers an arithmetic rule, not a biology. The label is used as a
                    target nowhere in this system.
                  </Note>
                </CardBody>
              </Card>

              <Card className="mt-5">
                <CardHeader><CardTitle>Where the data came from</CardTitle></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th>Source</Th><Th>DOI</Th><Th className="text-right">Rows</Th>
                      <Th>Used</Th><Th>What it is</Th></tr></thead>
                    <tbody>
                      {s.sources.map((x) => {
                        const unused = /no day/.test(x.what);
                        return (
                          <tr key={x.id}>
                            <Td className="font-mono text-xs">{x.id}</Td>
                            <Td>
                              <a href={`https://doi.org/${x.doi}`} target="_blank"
                                 rel="noopener noreferrer" className="text-accent underline">
                                {x.doi}
                              </a>
                            </Td>
                            <Td className="text-right tabular-nums">{x.rows}</Td>
                            <Td>
                              <Badge tone={unused ? "warn" : "good"}>
                                {unused ? "not fitted" : "fitted"}
                              </Badge>
                            </Td>
                            <Td className="text-xs text-mutedfg">{x.what}</Td>
                          </tr>
                        );
                      })}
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
