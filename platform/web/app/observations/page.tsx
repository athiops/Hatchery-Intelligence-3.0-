"use client";

import * as React from "react";
import { api, ApiError } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, ErrorBox, Input,
  Label, Note, PageHeader, ProvenanceBadge, Select, Spinner, Table, Td, Th, exportCsv,
} from "@/components/ui";

interface Obs {
  observation_id: string; variable: string; value: number | null; units: string | null;
  measured_at: string; available_at: string; below_detection: boolean; provenance: string;
}

const VARIABLES = ["temperature_c", "salinity_ppt", "ph", "dissolved_oxygen_mg_l",
  "total_vibrio_cfu_ml", "green_vibrio_cfu_ml", "survival_pct"];

export default function ObservationsPage() {
  const [batch, setBatch] = React.useState("B1");
  const [rows, setRows] = React.useState<Obs[] | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [loading, setLoading] = React.useState(false);
  const [form, setForm] = React.useState({
    variable: "temperature_c", value: "", units: "C",
    measured_at: "", available_at: "", below_detection: false, provenance: "real",
  });
  const [formErr, setFormErr] = React.useState<string | null>(null);
  const [ok, setOk] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    setLoading(true); setErr(null);
    try { setRows(await api<Obs[]>(`/api/v1/observations?batch_id=${encodeURIComponent(batch)}`)); }
    catch (e) { setErr(e); setRows(null); } finally { setLoading(false); }
  }, [batch]);

  React.useEffect(() => { void load(); }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault(); setFormErr(null); setOk(null);
    if (!form.measured_at || !form.available_at)
      return setFormErr("Both timestamps are required — eligibility cannot be decided without them.");
    if (new Date(form.available_at) < new Date(form.measured_at))
      return setFormErr("available_at precedes measured_at. The API rejects this too; it is not a display rule.");
    if (form.value === "" && !form.below_detection)
      return setFormErr("A null value must be explained by marking it below detection.");
    try {
      await api("/api/v1/observations", {
        method: "POST",
        body: JSON.stringify({
          batch_id: batch, variable: form.variable,
          value: form.value === "" ? null : Number(form.value),
          units: form.units || null,
          measured_at: new Date(form.measured_at).toISOString(),
          available_at: new Date(form.available_at).toISOString(),
          below_detection: form.below_detection, provenance: form.provenance,
        }),
      });
      setOk("Observation recorded.");
      setForm({ ...form, value: "", measured_at: "", available_at: "", below_detection: false });
      await load();
    } catch (e2) { setFormErr(e2 instanceof ApiError ? e2.message : String(e2)); }
  }

  const lag = (o: Obs) =>
    ((new Date(o.available_at).getTime() - new Date(o.measured_at).getTime()) / 3.6e6).toFixed(1);

  return (
    <>
      <PageHeader title="Observations"
        lead="Every measurement carries two timestamps: when it was taken, and when a decision-maker could first have seen it. The second is what eligibility reads." />

      <Note tone="accent">
        <strong>available_at is not metadata.</strong> A culture plated on day 3 and read on day 5
        was not available on day 3. Recording the read time is what keeps a model out of the future.
      </Note>

      <div className="mt-5 grid gap-5 xl:grid-cols-[380px_1fr]">
        <Card>
          <CardHeader><CardTitle>Record an observation</CardTitle></CardHeader>
          <CardBody>
            <form onSubmit={create} className="space-y-3">
              <div><Label htmlFor="b">Batch</Label>
                <Input id="b" value={batch} onChange={(e) => setBatch(e.target.value)} /></div>
              <div><Label htmlFor="v">Variable</Label>
                <Select id="v" value={form.variable}
                        onChange={(e) => setForm({ ...form, variable: e.target.value })}>
                  {VARIABLES.map((v) => <option key={v} value={v}>{v}</option>)}
                </Select></div>
              <div className="grid grid-cols-2 gap-2">
                <div><Label htmlFor="val">Value</Label>
                  <Input id="val" type="number" step="any" value={form.value}
                         disabled={form.below_detection}
                         onChange={(e) => setForm({ ...form, value: e.target.value })} /></div>
                <div><Label htmlFor="u">Units</Label>
                  <Input id="u" value={form.units}
                         onChange={(e) => setForm({ ...form, units: e.target.value })} /></div>
              </div>
              <label className="flex items-center gap-2 text-xs">
                <input type="checkbox" checked={form.below_detection}
                       onChange={(e) => setForm({ ...form, below_detection: e.target.checked, value: "" })}
                       className="h-3.5 w-3.5 rounded border-border" />
                Below detection limit (value stays null, and is not imputed as zero)
              </label>
              <div><Label htmlFor="m">Measured at</Label>
                <Input id="m" type="datetime-local" value={form.measured_at}
                       onChange={(e) => setForm({ ...form, measured_at: e.target.value })} /></div>
              <div><Label htmlFor="a">Available at</Label>
                <Input id="a" type="datetime-local" value={form.available_at}
                       onChange={(e) => setForm({ ...form, available_at: e.target.value })} /></div>
              <div><Label htmlFor="pr">Provenance</Label>
                <Select id="pr" value={form.provenance}
                        onChange={(e) => setForm({ ...form, provenance: e.target.value })}>
                  <option value="real">real</option>
                  <option value="synthetic">synthetic</option>
                  <option value="imported_published">imported_published</option>
                </Select></div>
              {formErr && <p className="text-xs text-bad" role="alert">{formErr}</p>}
              {ok && <p className="text-xs text-good" role="status">{ok}</p>}
              <Button type="submit">Record</Button>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHeader className="flex items-center justify-between">
            <div><CardTitle>Observations for {batch}</CardTitle>
              <CardDesc>Ordered by availability, which is the order a decision-maker learned them.</CardDesc></div>
            <div className="flex gap-2">
              <Button size="sm" variant="outline" disabled={!rows?.length}
                      onClick={() => exportCsv("observations.csv", rows ?? [])}>Export</Button>
              <Button size="sm" variant="outline" onClick={() => void load()}>Reload</Button>
            </div>
          </CardHeader>
          <CardBody>
            {loading ? <Spinner label="Loading" />
              : err ? <ErrorBox error={err} />
              : !rows?.length
                ? <Empty title="No observations" hint="Record one on the left, or upload a CSV." />
                : (
                  <Table>
                    <thead><tr><Th>Variable</Th><Th className="text-right">Value</Th>
                      <Th>Measured</Th><Th>Available</Th><Th className="text-right">Lag (h)</Th>
                      <Th>Provenance</Th></tr></thead>
                    <tbody>
                      {rows.map((o) => (
                        <tr key={o.observation_id}>
                          <Td>{o.variable}</Td>
                          <Td className="text-right tabular-nums">
                            {o.below_detection
                              ? <Badge tone="neutral">below detection</Badge>
                              : <>{o.value}{o.units ? <span className="text-mutedfg"> {o.units}</span> : null}</>}
                          </Td>
                          <Td className="text-xs text-mutedfg">{o.measured_at.replace("T", " ").slice(0, 16)}</Td>
                          <Td className="text-xs text-mutedfg">{o.available_at.replace("T", " ").slice(0, 16)}</Td>
                          <Td className="text-right tabular-nums">{lag(o)}</Td>
                          <Td><ProvenanceBadge value={o.provenance} /></Td>
                        </tr>
                      ))}
                    </tbody>
                  </Table>
                )}
          </CardBody>
        </Card>
      </div>
    </>
  );
}
