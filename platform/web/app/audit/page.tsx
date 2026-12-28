"use client";

import * as React from "react";
import { api } from "@/lib/api";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Empty, ErrorBox, Input,
  Note, PageHeader, Select, Spinner, Table, Td, Th, exportCsv,
} from "@/components/ui";

interface Event {
  event_id: string; occurred_at: string; actor: string; action: string;
  entity: string; entity_id: string; after: Record<string, unknown> | null;
}

export default function AuditPage() {
  const [entity, setEntity] = React.useState("");
  const [actor, setActor] = React.useState("");
  const [rows, setRows] = React.useState<Event[] | null>(null);
  const [err, setErr] = React.useState<unknown>(null);
  const [loading, setLoading] = React.useState(false);
  const [open, setOpen] = React.useState<string | null>(null);

  const load = React.useCallback(async () => {
    setLoading(true); setErr(null);
    const q = new URLSearchParams();
    if (entity) q.set("entity", entity);
    if (actor) q.set("actor", actor);
    try { setRows(await api<Event[]>(`/api/v1/audit/events?${q}`)); }
    catch (e) { setErr(e); setRows(null); } finally { setLoading(false); }
  }, [entity, actor]);

  React.useEffect(() => { void load(); }, [load]);

  return (
    <>
      <PageHeader title="Audit log"
        lead="Append-only. The service exposes no function that updates or deletes an event, and the database revokes UPDATE and DELETE on the table." />

      <Note tone="accent">
        An abstention is an audited action, not an absence of one. A refusal to score is written
        with its gate and reason, so a later reviewer can see that the system was asked and
        declined, rather than that nothing happened.
      </Note>

      <Card className="mt-5">
        <CardHeader className="flex flex-wrap items-end justify-between gap-3">
          <div><CardTitle>Events</CardTitle>
            <CardDesc>Most recent first. Click a row to see the recorded state.</CardDesc></div>
          <div className="flex items-end gap-2">
            <div><label className="mb-1 block text-[11px] text-mutedfg" htmlFor="en">Entity</label>
              <Select id="en" value={entity} onChange={(e) => setEntity(e.target.value)}
                      className="h-8 w-40 text-xs">
                <option value="">all</option>
                {["hatchery", "batch", "observation", "ingest_job", "decision", "abstention"]
                  .map((v) => <option key={v} value={v}>{v}</option>)}
              </Select></div>
            <div><label className="mb-1 block text-[11px] text-mutedfg" htmlFor="ac">Actor</label>
              <Input id="ac" value={actor} onChange={(e) => setActor(e.target.value)}
                     className="h-8 w-36 text-xs" placeholder="username" /></div>
            <Button size="sm" variant="outline" onClick={() => void load()}>Apply</Button>
            <Button size="sm" variant="outline" disabled={!rows?.length}
                    onClick={() => exportCsv("audit.csv", (rows ?? []).map(
                      ({ after, ...r }) => ({ ...r, after: after ? JSON.stringify(after) : "" })))}>
              Export</Button>
          </div>
        </CardHeader>
        <CardBody>
          {loading ? <Spinner label="Loading events" />
            : err ? <ErrorBox error={err} />
            : !rows?.length
              ? <Empty title="No events match" hint="Clear the filters, or perform an action elsewhere in the platform." />
              : (
                <Table>
                  <thead><tr><Th>When</Th><Th>Actor</Th><Th>Action</Th>
                    <Th>Entity</Th><Th>Id</Th></tr></thead>
                  <tbody>
                    {rows.map((e) => (
                      <React.Fragment key={e.event_id}>
                        <tr onClick={() => setOpen(open === e.event_id ? null : e.event_id)}
                            className="cursor-pointer hover:bg-muted/60">
                          <Td className="whitespace-nowrap text-xs text-mutedfg">
                            {e.occurred_at.replace("T", " ").slice(0, 19)}</Td>
                          <Td>{e.actor}</Td>
                          <Td><Badge tone={e.action === "abstain" ? "warn"
                            : e.action === "create" ? "good" : "neutral"}>{e.action}</Badge></Td>
                          <Td>{e.entity}</Td>
                          <Td className="font-mono text-xs text-mutedfg">{e.entity_id}</Td>
                        </tr>
                        {open === e.event_id && (
                          <tr><Td colSpan={5} className="bg-muted/40">
                            <pre className="overflow-x-auto text-[11px] leading-relaxed">
                              {JSON.stringify(e.after ?? { note: "no state recorded for this action" }, null, 2)}
                            </pre>
                          </Td></tr>
                        )}
                      </React.Fragment>
                    ))}
                  </tbody>
                </Table>
              )}
        </CardBody>
      </Card>
    </>
  );
}
