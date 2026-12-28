"use client";

import * as React from "react";
import { api, ApiError } from "@/lib/api";
import {
  Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, ErrorBox, Input, Label,
  PageHeader, ProvenanceBadge, Select, Spinner, Table, Td, Th, exportCsv,
} from "@/components/ui";

interface Batch { batch_id: string; tank_id: string; provenance: string }

export default function BatchesPage() {
  const [hatchery, setHatchery] = React.useState("H1");
  const [rows, setRows] = React.useState<Batch[] | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [loading, setLoading] = React.useState(false);
  const [form, setForm] = React.useState({ batch_id: "", tank_id: "", provenance: "real" });
  const [formErr, setFormErr] = React.useState<string | null>(null);
  const [q, setQ] = React.useState("");

  const load = React.useCallback(async () => {
    setLoading(true); setErr(null);
    try {
      setRows(await api<Batch[]>(`/api/v1/batches?hatchery_id=${encodeURIComponent(hatchery)}`));
    } catch (e) { setErr(e); setRows(null); } finally { setLoading(false); }
  }, [hatchery]);

  React.useEffect(() => { void load(); }, [load]);

  async function create(e: React.FormEvent) {
    e.preventDefault(); setFormErr(null);
    if (!form.batch_id.trim() || !form.tank_id.trim())
      return setFormErr("Batch and tank identifiers are both required.");
    try {
      await api("/api/v1/batches", {
        method: "POST",
        body: JSON.stringify({ ...form, hatchery_id: hatchery }),
      });
      setForm({ batch_id: "", tank_id: "", provenance: "real" });
      await load();
    } catch (e2) {
      setFormErr(e2 instanceof ApiError ? e2.message : String(e2));
    }
  }

  const filtered = (rows ?? []).filter(
    (r) => r.batch_id.toLowerCase().includes(q.toLowerCase())
        || r.tank_id.toLowerCase().includes(q.toLowerCase()));

  return (
    <>
      <PageHeader title="Batches"
        lead="A batch is the unit a decision opportunity attaches to. Its identity is (hatchery, tank, stock date)." />

      <div className="grid gap-5 lg:grid-cols-[340px_1fr]">
        <Card>
          <CardHeader><CardTitle>Register a batch</CardTitle></CardHeader>
          <CardBody>
            <form onSubmit={create} className="space-y-3">
              <div><Label htmlFor="h">Hatchery</Label>
                <Input id="h" value={hatchery} onChange={(e) => setHatchery(e.target.value)} /></div>
              <div><Label htmlFor="b">Batch id</Label>
                <Input id="b" value={form.batch_id}
                       onChange={(e) => setForm({ ...form, batch_id: e.target.value })} /></div>
              <div><Label htmlFor="t">Tank id</Label>
                <Input id="t" value={form.tank_id}
                       onChange={(e) => setForm({ ...form, tank_id: e.target.value })} /></div>
              <div><Label htmlFor="p">Provenance</Label>
                <Select id="p" value={form.provenance}
                        onChange={(e) => setForm({ ...form, provenance: e.target.value })}>
                  <option value="real">real</option>
                  <option value="synthetic">synthetic</option>
                  <option value="imported_published">imported_published</option>
                </Select></div>
              {formErr && <p className="text-xs text-bad" role="alert">{formErr}</p>}
              <Button type="submit">Create batch</Button>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHeader className="flex flex-wrap items-center justify-between gap-2">
            <div><CardTitle>Batches in {hatchery}</CardTitle>
              <CardDesc>Access is scoped: an operator sees only their own hatchery.</CardDesc></div>
            <div className="flex gap-2">
              <Input value={q} onChange={(e) => setQ(e.target.value)} placeholder="Filter"
                     className="h-8 w-40 text-xs" />
              <Button size="sm" variant="outline" onClick={() => exportCsv("batches.csv", filtered)}
                      disabled={!filtered.length}>Export</Button>
              <Button size="sm" variant="outline" onClick={() => void load()}>Reload</Button>
            </div>
          </CardHeader>
          <CardBody>
            {loading ? <Spinner label="Loading batches" />
              : err ? <ErrorBox error={err} />
              : filtered.length === 0
                ? <Empty title="No batches" hint="Create one on the left, or change the hatchery." />
                : (
                  <Table>
                    <thead><tr><Th>Batch</Th><Th>Tank</Th><Th>Provenance</Th></tr></thead>
                    <tbody>
                      {filtered.map((b) => (
                        <tr key={b.batch_id}>
                          <Td className="font-medium">{b.batch_id}</Td>
                          <Td>{b.tank_id}</Td>
                          <Td><ProvenanceBadge value={b.provenance} /></Td>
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
