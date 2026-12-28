"use client";

import * as React from "react";
import Link from "next/link";
import { api, principal } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, Input, Label,
  Note, PageHeader, ProvenanceBadge, Select, Table, Td, Th,
} from "@/components/ui";

export default function HatcheriesPage() {
  const [id, setId] = React.useState("");
  const [region, setRegion] = React.useState("");
  const [prov, setProv] = React.useState("real");
  const [created, setCreated] = React.useState<{ id: string; region: string; prov: string }[]>([]);
  const [msg, setMsg] = React.useState<string | null>(null);
  const [err, setErr] = React.useState<string | null>(null);
  const [busy, setBusy] = React.useState(false);
  const p = principal();
  const allowed = p && (p.role === "administrator" || p.role === "data_steward");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null); setMsg(null);
    if (!/^[A-Za-z0-9_-]{1,64}$/.test(id))
      return setErr("Identifier must be 1–64 characters: letters, digits, hyphen or underscore.");
    setBusy(true);
    try {
      await api("/api/v1/hatcheries", {
        method: "POST",
        body: JSON.stringify({ hatchery_id: id, region: region || null, provenance: prov }),
      });
      setCreated((c) => [{ id, region, prov }, ...c]);
      setMsg(`Hatchery ${id} created and the action was written to the audit log.`);
      setId(""); setRegion("");
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
    } finally { setBusy(false); }
  }

  return (
    <>
      <PageHeader title="Hatcheries"
        lead="A hatchery is the clustering unit for every interval the platform reports, and the tenancy boundary for access control." />

      {!allowed && (
        <Note tone="warn">
          Your role may not create hatcheries. Sign in as an administrator or data steward to do
          so — the API enforces this, not the interface.
        </Note>
      )}

      <div className="mt-5 grid gap-5 lg:grid-cols-[360px_1fr]">
        <Card>
          <CardHeader><CardTitle>Register a hatchery</CardTitle>
            <CardDesc>Identifiers are pseudonymous; the re-identification key stays with the partner.</CardDesc></CardHeader>
          <CardBody>
            <form onSubmit={submit} className="space-y-3">
              <div><Label htmlFor="id">Hatchery id</Label>
                <Input id="id" value={id} onChange={(e) => setId(e.target.value)}
                       placeholder="H1" disabled={!allowed} /></div>
              <div><Label htmlFor="rg">Region (optional)</Label>
                <Input id="rg" value={region} onChange={(e) => setRegion(e.target.value)}
                       placeholder="Andhra Pradesh" disabled={!allowed} /></div>
              <div><Label htmlFor="pv">Provenance</Label>
                <Select id="pv" value={prov} onChange={(e) => setProv(e.target.value)} disabled={!allowed}>
                  <option value="real">real — partner supplied</option>
                  <option value="synthetic">synthetic — generated</option>
                  <option value="imported_published">imported_published</option>
                </Select>
                <p className="mt-1 text-[11px] text-mutedfg">
                  Declared on creation, never inferred, and carried on every row beneath it.
                </p></div>
              {err && <p className="text-xs text-bad" role="alert">{err}</p>}
              {msg && <p className="text-xs text-good" role="status">{msg}</p>}
              <Button type="submit" disabled={busy || !allowed}>
                {busy ? "Creating…" : "Create hatchery"}</Button>
            </form>
          </CardBody>
        </Card>

        <Card>
          <CardHeader><CardTitle>Created this session</CardTitle>
            <CardDesc>The API exposes no list-all endpoint: a hatchery&apos;s data is visible only to those scoped to it.</CardDesc></CardHeader>
          <CardBody>
            {created.length === 0 ? (
              <Empty title="Nothing created yet"
                     hint="Register a hatchery on the left, then add batches to it." />
            ) : (
              <Table>
                <thead><tr><Th>Id</Th><Th>Region</Th><Th>Provenance</Th><Th /></tr></thead>
                <tbody>
                  {created.map((c) => (
                    <tr key={c.id}>
                      <Td className="font-medium">{c.id}</Td>
                      <Td className="text-mutedfg">{c.region || "—"}</Td>
                      <Td><ProvenanceBadge value={c.prov} /></Td>
                      <Td><Link href={`/batches?hatchery=${c.id}`}
                                className="text-xs text-accent hover:underline">Batches →</Link></Td>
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
