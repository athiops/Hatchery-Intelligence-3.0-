"use client";

import * as React from "react";
import { API_BASE, logout, principal } from "@/lib/api";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Table, Td, Th,
} from "@/components/ui";

interface Health { status: string; api_version: string; scoring_enabled: boolean; database: string }

export default function SettingsPage() {
  const h = useApi<Health>("/api/v1/health");
  const [p, setP] = React.useState<ReturnType<typeof principal>>(null);
  React.useEffect(() => { setP(principal()); }, []);

  return (
    <>
      <PageHeader title="Settings"
        lead="What this build is configured to do, and what it is configured to refuse." />

      <Async state={h} label="Checking service">
        {(d) => (
          <Card>
            <CardHeader><CardTitle>Service</CardTitle></CardHeader>
            <CardBody>
              <Table>
                <tbody>
                  <tr><Td className="w-56 font-medium">API base</Td>
                    <Td className="font-mono text-xs">{API_BASE}</Td></tr>
                  <tr><Td className="font-medium">API version</Td><Td>{d.api_version}</Td></tr>
                  <tr><Td className="font-medium">Status</Td>
                    <Td><Badge tone={d.status === "ok" ? "good" : "bad"}>{d.status}</Badge></Td></tr>
                  <tr><Td className="font-medium">Database</Td><Td>{d.database}</Td></tr>
                  <tr><Td className="font-medium">Scoring</Td>
                    <Td><Badge tone={d.scoring_enabled ? "good" : "warn"}>
                      {d.scoring_enabled ? "enabled" : "disabled"}</Badge></Td></tr>
                </tbody>
              </Table>
            </CardBody>
          </Card>
        )}
      </Async>

      <Card className="mt-5">
        <CardHeader><CardTitle>Session</CardTitle>
          <CardDesc>The token is held in this browser only and is not sent anywhere but the API.</CardDesc></CardHeader>
        <CardBody>
          {p ? (
            <div className="flex flex-wrap items-center gap-3">
              <span className="text-sm">{p.username}</span>
              <Badge tone="accent">{p.role}</Badge>
              <span className="text-xs text-mutedfg">{p.hatcheryId ?? "all hatcheries"}</span>
              <Button size="sm" variant="outline"
                      onClick={() => { logout(); location.href = "/login"; }}>
                Sign out</Button>
            </div>
          ) : <p className="text-sm text-mutedfg">Not signed in.</p>}
        </CardBody>
      </Card>

      <Card className="mt-5">
        <CardHeader><CardTitle>Configured refusals</CardTitle>
          <CardDesc>These are properties of the build, not switches in this page.</CardDesc></CardHeader>
        <CardBody>
          <ul className="space-y-2 text-sm text-mutedfg">
            <li>· <strong className="text-fg">No vibriosis probability</strong> is returned while
              no model version is registered.</li>
            <li>· <strong className="text-fg">No treatment recommendation</strong> is produced;
              resistance analysis reports phenotypes, and prescribing stays with the clinician.</li>
            <li>· <strong className="text-fg">No row is imputed.</strong> A below-detection result
              stays null and is labelled, never substituted with zero or a detection limit.</li>
            <li>· <strong className="text-fg">No provenance is inferred.</strong> It is declared at
              upload and carried on every row.</li>
            <li>· <strong className="text-fg">No audit event can be altered.</strong> The service
              exposes no update or delete path, and the database revokes those rights.</li>
          </ul>
        </CardBody>
      </Card>

      <div className="mt-5">
        <Note>
          Version 1 is frozen. Nothing in this build writes to it; its 101 files are verified
          byte-identical to the uploaded archive.
        </Note>
      </div>
    </>
  );
}
