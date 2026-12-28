"use client";

import { useApi, Async } from "@/components/fetcher";
import { Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Table, Td, Th } from "@/components/ui";
import type { SystemStatus } from "@/lib/api";

const LABELS: Record<string, string> = {
  a1_model_on_real_linked_episodes: "A1 · a model is trained on real linked episodes",
  a2_internal_temporal_validation: "A2 · internal temporal validation passed",
  a3_external_site_validation: "A3 · external site validation passed",
  a4_external_calibration_in_range: "A4 · external calibration slope within [0.8, 1.25]",
  a5_leakage_assertions_pass: "A5 · all ten leakage assertions pass",
  a6_beats_best_baseline: "A6 · beats the best fixed baseline, interval excluding zero",
};

export default function SystemPage() {
  const s = useApi<SystemStatus>("/api/v1/system/status");
  return (
    <>
      <PageHeader title="System status"
        lead="Gate A conditions are reported individually. Scoring opens only when every one holds." />
      <Async state={s} label="Reading status">
        {(d) => (
          <>
            <Note tone="warn">{d.statement}</Note>
            <Card className="mt-5">
              <CardHeader>
                <CardTitle>Gate A — system level</CardTitle>
                <CardDesc>Each condition requires a stored experiment run as evidence; there is no manual override at any role.</CardDesc>
              </CardHeader>
              <CardBody>
                <Table>
                  <thead><tr><Th>Condition</Th><Th>State</Th></tr></thead>
                  <tbody>
                    {Object.entries(d.gate_a_conditions).map(([k, v]) => (
                      <tr key={k}>
                        <Td>{LABELS[k] ?? k}</Td>
                        <Td><Badge tone={v ? "good" : "bad"}>{v ? "met" : "not met"}</Badge></Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </CardBody>
            </Card>
            <div className="mt-4 grid gap-4 sm:grid-cols-2">
              <Card><CardBody>
                <p className="text-xs text-mutedfg">Model engine</p>
                <p className="mt-1 text-lg font-semibold">{d.model_engine}</p>
                <p className="mt-1 text-xs text-mutedfg">Its absence is a normal operating state, not a fault.</p>
              </CardBody></Card>
              <Card><CardBody>
                <p className="text-xs text-mutedfg">Scoring</p>
                <p className="mt-1 text-lg font-semibold">{d.scoring_enabled ? "enabled" : "disabled"}</p>
                <p className="mt-1 text-xs text-mutedfg">Every request to /decision/score returns an abstention.</p>
              </CardBody></Card>
            </div>
          </>
        )}
      </Async>
    </>
  );
}
