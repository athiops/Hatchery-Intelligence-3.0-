"use client";

import * as React from "react";
import { api, ApiError } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Label, Note,
  PageHeader, Select, Table, Td, Th,
} from "@/components/ui";

type Rule = "scheduled" | "suspicion" | "mixed" | "unknown";

interface Practice {
  name: string; feature_history: boolean; inspection_times: boolean;
  inspection_rule: Rule; probe_fraction: number; onset_time: boolean;
  detection_time: boolean; linkage: boolean;
}

interface Result {
  source: string;
  regime: "point" | "partial" | "none";
  reason: string;
  remedy: string;
  missing: string[];
  serves_prediction: boolean;
}

const TONE: Record<Result["regime"], "good" | "warn"> = {
  point: "good", partial: "warn", none: "warn",
};
const TITLE: Record<Result["regime"], string> = {
  point: "Point identified", partial: "Partially identified", none: "Not identified",
};

const FIELDS: { key: keyof Practice; label: string; hint: string }[] = [
  { key: "feature_history", label: "Repeated measurements",
    hint: "More than one observation per unit before the event" },
  { key: "linkage", label: "Unit-level linkage",
    hint: "Measurements join to the outcome on a unit key" },
  { key: "inspection_times", label: "Inspection times recorded",
    hint: "Every inspection, the negative ones included" },
  { key: "detection_time", label: "First positive recorded",
    hint: "When the condition was first detected" },
  { key: "onset_time", label: "Adjudicated onset recorded",
    hint: "An onset assigned by review, not a detection time" },
];

export default function InspectionPage() {
  const [p, setP] = React.useState<Practice>({
    name: "this hatchery", feature_history: true, inspection_times: false,
    inspection_rule: "suspicion", probe_fraction: 0, onset_time: false,
    detection_time: true, linkage: true,
  });
  const [out, setOut] = React.useState<Result | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);

  const assess = React.useCallback(async (practice: Practice) => {
    setBusy(true); setErr(null);
    try {
      setOut(await api<Result>("/api/v1/inspection/identification", {
        method: "POST", body: JSON.stringify({ practice }),
      }));
    } catch (e) {
      setErr(e instanceof ApiError ? e.message : (e as Error).message);
      setOut(null);
    } finally {
      setBusy(false);
    }
  }, []);

  React.useEffect(() => { void assess(p); /* eslint-disable-next-line */ }, []);

  return (
    <>
      <PageHeader
        title="Inspection-process analysis"
        lead="Early-warning performance can only be scored against an onset risk that the recording practice makes recoverable. This reports which identification regime a practice permits and what would change it. It assesses recording practice, not tanks, and returns no prediction."
      />

      <Card>
        <CardHeader>
          <CardTitle>Recording practice</CardTitle>
          <CardDesc>How inspections and outcomes are written down.</CardDesc>
        </CardHeader>
        <CardBody>
          <div className="grid gap-4 sm:grid-cols-2">
            {FIELDS.map((f) => (
              <label key={String(f.key)}
                     className="flex cursor-pointer gap-3 rounded-md border border-border p-3 hover:bg-muted/40">
                <input type="checkbox" className="mt-0.5 accent-accent"
                       checked={Boolean(p[f.key])}
                       onChange={(e) => setP({ ...p, [f.key]: e.target.checked })} />
                <span>
                  <span className="block text-sm font-medium">{f.label}</span>
                  <span className="block text-xs text-mutedfg">{f.hint}</span>
                </span>
              </label>
            ))}
            <div className="rounded-md border border-border p-3">
              <Label htmlFor="rule">What triggers an inspection</Label>
              <Select id="rule" value={p.inspection_rule}
                      onChange={(e) => setP({ ...p, inspection_rule: e.target.value as Rule })}>
                <option value="suspicion">Suspicion — mortality or clinical signs</option>
                <option value="scheduled">A fixed schedule</option>
                <option value="mixed">Both</option>
                <option value="unknown">Not documented</option>
              </Select>
              <Label htmlFor="probe" className="mt-3">
                Share drawn independently of the tank&apos;s state:{" "}
                <span className="font-semibold tabular-nums">
                  {(p.probe_fraction * 100).toFixed(0)}%
                </span>
              </Label>
              <input id="probe" type="range" min={0} max={100} step={5}
                     className="w-full accent-accent" value={p.probe_fraction * 100}
                     onChange={(e) =>
                       setP({ ...p, probe_fraction: Number(e.target.value) / 100 })} />
            </div>
          </div>
          <div className="mt-4">
            <Button onClick={() => void assess(p)} disabled={busy}>
              {busy ? "Assessing…" : "Assess this practice"}
            </Button>
          </div>
          {err && <Note tone="warn">{err}</Note>}
        </CardBody>
      </Card>

      {out && (
        <Card className="mt-5">
          <CardHeader>
            <CardTitle>
              {TITLE[out.regime]} <Badge tone={TONE[out.regime]}>{out.regime.toUpperCase()}</Badge>
            </CardTitle>
            <CardDesc>{out.reason}</CardDesc>
          </CardHeader>
          <CardBody>
            <Note tone={out.regime === "point" ? "accent" : "warn"}>
              <strong>What would change it.</strong> {out.remedy}
            </Note>
            {out.missing.length > 0 && (
              <Table className="mt-4">
                <thead><tr><Th>Not recorded</Th></tr></thead>
                <tbody>{out.missing.map((m) => <tr key={m}><Td>{m}</Td></tr>)}</tbody>
              </Table>
            )}
            <p className="mt-4 text-xs text-mutedfg">
              A verdict of <em>not identified</em> says more than a wide interval: no bound
              can be formed at all. Under the two-rate inspection model, recording the last
              negative inspection is what moves a source from partially identified to point
              identified, and recording every inspection adds nothing beyond that — both
              verified by exact linear programming in the derivations shipped with this
              release.
            </p>
          </CardBody>
        </Card>
      )}
    </>
  );
}
