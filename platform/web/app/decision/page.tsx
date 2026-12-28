"use client";

import * as React from "react";
import { api, type DecisionResult, type EligibilityResult } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Input, Label, Note, PageHeader, Select, Table, Td, Th,
} from "@/components/ui";

const FEATURES = ["temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l"] as const;
const DEFAULTS: Record<string, string> = {
  temperature_c: "29.1", salinity_ppt: "32.0", ph: "7.9", dissolved_oxygen_mg_l: "5.4",
};

function iso(offsetHours: number) {
  return new Date(Date.now() + offsetHours * 3_600_000).toISOString().slice(0, 16);
}

export default function DecisionPage() {
  const [hatchery, setHatchery] = React.useState("H1");
  const [batch, setBatch] = React.useState("B1");
  const [endpoint, setEndpoint] = React.useState("early");
  const [instant, setInstant] = React.useState(iso(0));
  const [measured, setMeasured] = React.useState(iso(-3));
  const [available, setAvailable] = React.useState(iso(-1));
  const [feat, setFeat] = React.useState<Record<string, string>>(DEFAULTS);
  const [elig, setElig] = React.useState<EligibilityResult | null>(null);
  const [result, setResult] = React.useState<DecisionResult | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  function opportunity() {
    return {
      opportunity_id: `OPP-${Date.now()}`,
      hatchery_id: hatchery, batch_id: batch,
      decision_instant: new Date(instant).toISOString(),
      features: Object.fromEntries(
        FEATURES.map((f) => [f, feat[f] === "" ? null : Number(feat[f])]),
      ),
      feature_measured_at: new Date(measured).toISOString(),
      feature_available_at: new Date(available).toISOString(),
      followup_until: new Date(new Date(instant).getTime() + 72 * 3_600_000).toISOString(),
      provenance: "real",
    };
  }

  async function run(e: React.FormEvent) {
    e.preventDefault();
    setBusy(true); setErr(null); setResult(null); setElig(null);
    try {
      const op = opportunity();
      setElig(await api<EligibilityResult>(
        `/api/v1/eligibility/evaluate?endpoint=${endpoint}`,
        { method: "POST", body: JSON.stringify(op) }));
      setResult(await api<DecisionResult>("/api/v1/decision/score",
        { method: "POST", body: JSON.stringify({ opportunity: op, endpoint }) }));
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
    } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Decision support"
        lead="Submit a decision opportunity. The system returns either a score or an explicit abstention naming the gate that fired and what would resolve it." />

      <Note tone="warn">
        No validated model exists, so every request abstains at gate A. That is the designed
        behaviour. An abstention is never a probability of zero.
      </Note>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Decision opportunity</CardTitle>
            <CardDesc>Feature timestamps are separate from the decision instant on purpose; that is what the eligibility contract reads.</CardDesc>
          </CardHeader>
          <CardBody>
            <form onSubmit={run} className="space-y-3">
              <div className="grid gap-3 sm:grid-cols-2">
                <div><Label htmlFor="h">Hatchery</Label>
                  <Input id="h" value={hatchery} onChange={(e) => setHatchery(e.target.value)} /></div>
                <div><Label htmlFor="b">Batch</Label>
                  <Input id="b" value={batch} onChange={(e) => setBatch(e.target.value)} /></div>
                <div><Label htmlFor="e">Endpoint</Label>
                  <Select id="e" value={endpoint} onChange={(e) => setEndpoint(e.target.value)}>
                    <option value="early">early warning</option>
                    <option value="mdr">multidrug resistance</option>
                  </Select></div>
                <div><Label htmlFor="t">Decision instant t</Label>
                  <Input id="t" type="datetime-local" value={instant} onChange={(e) => setInstant(e.target.value)} /></div>
                <div><Label htmlFor="m">Feature measured at</Label>
                  <Input id="m" type="datetime-local" value={measured} onChange={(e) => setMeasured(e.target.value)} /></div>
                <div><Label htmlFor="a">Feature available at</Label>
                  <Input id="a" type="datetime-local" value={available} onChange={(e) => setAvailable(e.target.value)} /></div>
              </div>
              <fieldset className="rounded-md border border-border p-3">
                <legend className="px-1 text-xs font-medium">Features (blank = missing)</legend>
                <div className="grid gap-3 sm:grid-cols-2">
                  {FEATURES.map((f) => (
                    <div key={f}>
                      <Label htmlFor={f}>{f}</Label>
                      <Input id={f} value={feat[f]} inputMode="decimal"
                             onChange={(e) => setFeat({ ...feat, [f]: e.target.value })} />
                    </div>
                  ))}
                </div>
              </fieldset>
              <div className="flex gap-2">
                <Button type="submit" disabled={busy}>{busy ? "Evaluating…" : "Request decision support"}</Button>
                <Button type="button" variant="outline"
                        onClick={() => setAvailable(iso(1))}>Make the feature arrive late</Button>
                <Button type="button" variant="outline"
                        onClick={() => setFeat({ ...feat, ph: "" })}>Blank a feature</Button>
              </div>
            </form>
          </CardBody>
        </Card>

        <div className="space-y-5">
          {err && <Note tone="warn"><strong>Request failed.</strong> {err}</Note>}

          {elig && (
            <Card>
              <CardHeader><CardTitle>Eligibility verdict</CardTitle>
                <CardDesc>Gate B is evaluated before any model is consulted.</CardDesc></CardHeader>
              <CardBody>
                <Table>
                  <tbody>
                    <tr><Th>Eligible</Th><Td>
                      <Badge tone={elig.eligible ? "good" : "bad"}>{elig.eligible ? "yes" : "no"}</Badge></Td></tr>
                    <tr><Th>Verdict</Th><Td><code className="text-xs">{elig.verdict}</code></Td></tr>
                    <tr><Th>Label</Th><Td>{elig.label === null ? "—" : elig.label}</Td></tr>
                    <tr><Th>Horizon</Th><Td>{elig.horizon_hours} h</Td></tr>
                  </tbody>
                </Table>
              </CardBody>
            </Card>
          )}

          {result && (
            <Card className={result.outcome === "abstained" ? "border-warn/40" : ""}>
              <CardHeader>
                <CardTitle>
                  {result.outcome === "abstained" ? "No estimate issued" : "Score"}
                </CardTitle>
                <CardDesc>
                  {result.outcome === "abstained"
                    ? "The system declined to score and said why."
                    : "A gated-in model produced this estimate."}
                </CardDesc>
              </CardHeader>
              <CardBody>
                {result.outcome === "abstained" ? (
                  <div className="space-y-3">
                    <div className="flex items-center gap-2">
                      <Badge tone="warn">ABSTAINED</Badge>
                      <Badge tone="neutral">gate {result.gate}</Badge>
                    </div>
                    <div>
                      <p className="text-xs text-mutedfg">Reason</p>
                      <p className="font-mono text-sm">{result.reason}</p>
                    </div>
                    <div>
                      <p className="text-xs text-mutedfg">What would resolve it</p>
                      <p className="text-sm">{result.resolves_if}</p>
                    </div>
                    {Object.keys(result.detail).length > 0 && (
                      <div>
                        <p className="text-xs text-mutedfg">Detail</p>
                        <pre className="mt-1 overflow-x-auto rounded bg-muted p-2 text-[11px]">
{JSON.stringify(result.detail, null, 2)}
                        </pre>
                      </div>
                    )}
                    <Note>
                      This is not a risk of zero. No probability is returned, and the response
                      carries no model version because no model was consulted.
                    </Note>
                  </div>
                ) : (
                  <p className="text-3xl font-semibold tabular-nums">
                    {(result.probability * 100).toFixed(1)}%
                  </p>
                )}
              </CardBody>
            </Card>
          )}
        </div>
      </div>
    </>
  );
}
