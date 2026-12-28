"use client";

import * as React from "react";
import { api, ApiError } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, ErrorBox, Input, Label,
  Note, PageHeader, Select, Table, Td, Th,
} from "@/components/ui";

interface Verdict {
  eligible: boolean; endpoint: string; verdict: string;
  checks: Record<string, boolean | null>;
  features_used: Record<string, number | null>;
  label: number | null; split: string | null;
  decision_instant: string; horizon_hours: number;
}

const CHECK_TEXT: Record<string, string> = {
  features_present: "Every required feature has a value that was available at or before the decision instant",
  history_valid: "measured_at ≤ available_at ≤ decision instant for the features used",
  prospective: "Onset is absent, or strictly after the decision instant",
  label_resolvable: "The outcome resolves to a case or a control inside the horizon, with the ordering of onset, confirmation, review and result respected",
};

const VERDICT_TEXT: Record<string, string> = {
  eligible: "Admissible at this instant.",
  feature_missing: "At least one required feature had no value available by this instant.",
  feature_unavailable_at_decision_instant: "A feature used was not yet available when the decision would have been made.",
  onset_at_or_before_decision_instant: "Onset was already present, so this is not a pre-onset decision.",
  no_resolvable_label: "Neither a confirmed case inside the horizon nor a fully followed-up control.",
  confirmation_precedes_onset: "Confirmation is recorded before onset, which cannot be.",
  review_precedes_confirmation: "Review is recorded before confirmation.",
  result_available_at_or_before_review: "The resistance result was already readable at review, so predicting it is not a prediction.",
  label_known_after_training_cut: "The label became knowable only after the training cut.",
};

export default function EligibilityPage() {
  const [endpoint, setEndpoint] = React.useState("early");
  const [batch, setBatch] = React.useState("B1");
  const [instant, setInstant] = React.useState("");
  const [horizon, setHorizon] = React.useState("48");
  const [v, setV] = React.useState<Verdict | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [busy, setBusy] = React.useState(false);

  async function check(e: React.FormEvent) {
    e.preventDefault();
    setErr(null); setV(null);
    if (!instant) return setErr(new Error("Choose a decision instant."));
    setBusy(true);
    try {
      setV(await api<Verdict>("/api/v1/eligibility/evaluate-batch", {
        method: "POST",
        body: JSON.stringify({
          endpoint, batch_id: batch,
          decision_instant: new Date(instant).toISOString(),
          horizon_hours: Number(horizon),
        }),
      }));
    } catch (e2) { setErr(e2 instanceof ApiError ? e2 : new Error(String(e2))); }
    finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Eligibility contract"
        lead="A record is admissible only if measured ≤ available ≤ t < onset ≤ t + H. The engine answers for a single batch at a single instant, and says why." />

      <Note tone="accent">
        The engine depends on the standard library and on the schema package, which uses Pydantic.
        It imports no scientific stack and nothing from the model engine — a test enforces that
        boundary, so a verdict cannot quietly depend on a model.
      </Note>

      <div className="mt-5 grid gap-5 lg:grid-cols-[340px_1fr]">
        <Card>
          <CardHeader><CardTitle>Evaluate</CardTitle></CardHeader>
          <CardBody>
            <form onSubmit={check} className="space-y-3">
              <div><Label htmlFor="e">Endpoint</Label>
                <Select id="e" value={endpoint} onChange={(ev) => setEndpoint(ev.target.value)}>
                  <option value="early">early — pre-onset vibriosis</option>
                  <option value="mdr">mdr — multidrug resistance</option>
                </Select></div>
              <div><Label htmlFor="b">Batch</Label>
                <Input id="b" value={batch} onChange={(ev) => setBatch(ev.target.value)} /></div>
              <div><Label htmlFor="t">Decision instant</Label>
                <Input id="t" type="datetime-local" value={instant}
                       onChange={(ev) => setInstant(ev.target.value)} /></div>
              <div><Label htmlFor="h">Horizon (hours)</Label>
                <Select id="h" value={horizon} onChange={(ev) => setHorizon(ev.target.value)}>
                  <option value="24">24</option><option value="48">48</option><option value="72">72</option>
                </Select></div>
              <Button type="submit" disabled={busy}>{busy ? "Evaluating…" : "Evaluate"}</Button>
            </form>
          </CardBody>
        </Card>

        <div className="space-y-5">
          {err ? <ErrorBox error={err} /> : null}
          {v && (
            <>
              <Card className={v.eligible ? "border-good/40" : "border-warn/40"}>
                <CardHeader className="flex items-center justify-between">
                  <div><CardTitle>Verdict</CardTitle>
                    <CardDesc>{v.endpoint} · {v.horizon_hours} h horizon ·{" "}
                      {v.decision_instant.replace("T", " ").slice(0, 16)}</CardDesc></div>
                  <Badge tone={v.eligible ? "good" : "warn"}>
                    {v.eligible ? "ELIGIBLE" : "NOT ELIGIBLE"}</Badge>
                </CardHeader>
                <CardBody>
                  <code className={`rounded px-1.5 py-0.5 text-xs ${
                    v.eligible ? "bg-good/10 text-good" : "bg-warn/10 text-warn"}`}>{v.verdict}</code>
                  <p className="mt-2 text-sm text-mutedfg">
                    {VERDICT_TEXT[v.verdict] ?? "No description is recorded for this verdict."}</p>
                  {v.eligible && (
                    <p className="mt-2 text-sm">
                      Label: <strong>{v.label}</strong>
                      {v.split ? <span className="text-mutedfg"> · split {v.split}</span> : null}
                    </p>)}
                  <div className="mt-3 flex flex-wrap gap-1.5">
                    {Object.entries(v.features_used).map(([k, val]) => (
                      <code key={k} className={`rounded px-1.5 py-0.5 text-[11px] ${
                        val === null ? "bg-warn/10 text-warn" : "bg-muted text-mutedfg"}`}>
                        {k}: {val === null ? "unavailable" : val}</code>
                    ))}
                  </div>
                  <p className="mt-3 text-xs text-mutedfg">
                    The verdict and its reasons are written to the audit log, so an exclusion can
                    be reconstructed months later rather than re-derived.
                  </p>
                </CardBody>
              </Card>

              <Card>
                <CardHeader><CardTitle>Leakage assertions</CardTitle>
                  <CardDesc>Checked in order; the engine stops at the first failure, so later conditions read &quot;not reached&quot; rather than pass.</CardDesc></CardHeader>
                <CardBody>
                  <Table>
                    <thead><tr><Th className="w-16">Id</Th><Th>Assertion</Th><Th className="w-24">Result</Th></tr></thead>
                    <tbody>
                      {Object.entries(v.checks).map(([k, pass], i) => (
                        <tr key={k}>
                          <Td className="font-mono text-xs text-mutedfg">L{i + 1}</Td>
                          <Td><div className="font-medium">{k.replace(/_/g, " ")}</div>
                            <div className="text-xs text-mutedfg">{CHECK_TEXT[k] ?? ""}</div></Td>
                          <Td>{pass === null
                            ? <Badge tone="neutral">not reached</Badge>
                            : <Badge tone={pass ? "good" : "bad"}>{pass ? "pass" : "fail"}</Badge>}</Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                </CardBody>
              </Card>
            </>
          )}
        </div>
      </div>
    </>
  );
}
