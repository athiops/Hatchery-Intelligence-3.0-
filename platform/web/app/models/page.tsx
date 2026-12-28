"use client";

import Link from "next/link";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, Note, PageHeader, Stat,
  Table, Td, Th,
} from "@/components/ui";

interface Metrics { mae: number; r2: number; estimator?: string; folds?: number; design?: string }
interface Candidate {
  id: string;
  target: string;
  is_vibriosis_model: boolean;
  may_be_used_for_vibriosis: boolean;
  status: string;
  trained_on: {
    rows: number; pooled_rows: number; studies_fitted: number;
    studies_pooled: number; units: number; source: string;
  };
  validation: {
    within_study: Metrics;
    leave_one_study_out: Metrics;
    mean_baseline_leave_one_study_out: Metrics;
    residual_interval_pp: [number, number];
    all_estimators: Record<string, Record<string, Metrics>>;
  };
  verdict: string;
}
interface Registry {
  models: Candidate[];
  scoring_enabled: boolean;
  reason: string;
  lifecycle: { stage: string; requirement: string; satisfied: boolean }[];
}

const n2 = (v: number) => v.toFixed(2);
const n3 = (v: number) => v.toFixed(3);

export default function ModelsPage() {
  const r = useApi<Registry>("/api/v1/models");
  return (
    <>
      <PageHeader
        title="Model registry"
        lead="A version may be served only once every lifecycle stage is satisfied. A candidate that has been trained and measured is listed here whether or not it passed, so that a failure is visible rather than absent."
      />
      <Async state={r} label="Loading registry">
        {(d) => (
          <>
            <Note tone={d.scoring_enabled ? "accent" : "warn"}>
              <Badge tone={d.scoring_enabled ? "good" : "warn"}>
                {d.scoring_enabled ? "SCORING ENABLED" : "SCORING DISABLED"}
              </Badge>{" "}
              {d.reason}
            </Note>

            {d.models.length === 0 ? (
              <Card className="mt-5">
                <CardBody>
                  <Empty
                    title="No candidates"
                    hint="A candidate appears here once it has been trained, whether or not it passed validation."
                  />
                </CardBody>
              </Card>
            ) : (
              d.models.map((m) => {
                const w = m.validation.within_study;
                const a = m.validation.leave_one_study_out;
                const b = m.validation.mean_baseline_leave_one_study_out;
                const [lo, hi] = m.validation.residual_interval_pp;
                return (
                  <Card className="mt-5" key={m.id}>
                    <CardHeader>
                      <CardTitle>
                        <span className="font-mono text-sm">{m.id}</span>{" "}
                        <Badge tone="warn">not served</Badge>
                      </CardTitle>
                      <CardDesc>
                        Target: <strong>{m.target.replace(/_/g, " ")}</strong>. This is not a
                        vibriosis model and may not be used as one.
                      </CardDesc>
                    </CardHeader>
                    <CardBody>
                      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                        <Stat label="Within study (MAE)" value={`${n2(w.mae)} pp`}
                              hint={`${w.estimator}, ${w.design}`} />
                        <Stat label="Held-out study (MAE)" value={`${n2(a.mae)} pp`} tone="warn"
                              hint={`${a.estimator}, ${a.folds} folds`} />
                        <Stat label="Mean baseline (MAE)" value={`${n2(b.mae)} pp`}
                              hint="what the candidate must beat" />
                        <Stat label="Held-out R²" value={n3(a.r2)} tone="bad"
                              hint="1.0 is perfect, 0 is the baseline" />
                      </div>

                      <Note tone="warn">
                        {m.verdict} The 10th–90th percentile of held-out residuals spans{" "}
                        {lo} to +{hi} percentage points.
                      </Note>

                      <Table className="mt-4">
                        <thead>
                          <tr>
                            <Th>Estimator</Th>
                            <Th className="text-right">Within MAE</Th>
                            <Th className="text-right">Within R²</Th>
                            <Th className="text-right">Held-out MAE</Th>
                            <Th className="text-right">Held-out R²</Th>
                          </tr>
                        </thead>
                        <tbody>
                          {Object.keys(m.validation.all_estimators.task1_within_study).map((k) => {
                            const wi = m.validation.all_estimators.task1_within_study[k];
                            const ac = m.validation.all_estimators.task1_leave_one_study_out[k];
                            return (
                              <tr key={k}>
                                <Td>{k}</Td>
                                <Td className="text-right tabular-nums">{n2(wi.mae)}</Td>
                                <Td className="text-right tabular-nums">{n3(wi.r2)}</Td>
                                <Td className="text-right tabular-nums">{n2(ac.mae)}</Td>
                                <Td className="text-right tabular-nums">{n3(ac.r2)}</Td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </Table>

                      <p className="mt-4 text-xs text-mutedfg">
                        Trained on {m.trained_on.rows} rows of {m.trained_on.pooled_rows} pooled,
                        over {m.trained_on.units} tanks or samples, from{" "}
                        {m.trained_on.studies_fitted} of {m.trained_on.studies_pooled} sources —{" "}
                        {m.trained_on.source}.{" "}
                        <Link href="/models/survival" className="text-accent underline">
                          Explore what it predicts
                        </Link>
                      </p>
                    </CardBody>
                  </Card>
                );
              })
            )}

            <Card className="mt-5">
              <CardHeader>
                <CardTitle>Lifecycle gates</CardTitle>
                <CardDesc>Each must be satisfied before a version can serve a score.</CardDesc>
              </CardHeader>
              <CardBody>
                <ol className="space-y-3">
                  {d.lifecycle.map((s, i) => (
                    <li key={s.stage} className="flex gap-3">
                      <span
                        className={`mt-0.5 flex h-6 w-6 shrink-0 items-center justify-center rounded-full text-xs font-medium ${
                          s.satisfied ? "bg-good/10 text-good" : "bg-muted text-mutedfg"
                        }`}
                      >
                        {s.satisfied ? "✓" : i + 1}
                      </span>
                      <div>
                        <div className="text-sm font-medium">{s.stage}</div>
                        <div className="text-xs text-mutedfg">{s.requirement}</div>
                      </div>
                    </li>
                  ))}
                </ol>
              </CardBody>
            </Card>
          </>
        )}
      </Async>
    </>
  );
}
