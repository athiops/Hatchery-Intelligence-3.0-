"use client";

import { principal } from "@/lib/api";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Table, Td, Th,
} from "@/components/ui";

const ROLES: { role: string; can: string[]; cannot: string[] }[] = [
  { role: "administrator",
    can: ["Create hatcheries", "Read any hatchery", "Read the audit log", "Issue development tokens"],
    cannot: ["Alter or delete an audit event", "Enable scoring without a registered model version"] },
  { role: "data_steward",
    can: ["Create hatcheries and batches", "Upload CSV data", "Read quality reports"],
    cannot: ["Read a hatchery outside their tenancy", "Alter an audit event"] },
  { role: "laboratory",
    can: ["Record culture and susceptibility results", "Read resistance analyses"],
    cannot: ["Create hatcheries", "Read another hatchery's batches"] },
  { role: "hatchery_operator",
    can: ["Record observations for their own hatchery", "Read their own batches",
          "Request a decision and see the abstention"],
    cannot: ["Read another hatchery's data", "Create hatcheries", "Upload bulk data for others"] },
  { role: "researcher",
    can: ["Read research experiment output", "Read de-identified aggregates"],
    cannot: ["Read raw hatchery data outside their tenancy", "Write any hatchery record"] },
];

export default function UsersPage() {
  const p = principal();
  return (
    <>
      <PageHeader title="Roles and access"
        lead="Five roles, enforced in the API by dependency, not in the interface. Hiding a button is not access control; the endpoint refuses the call." />

      {p && (
        <Card className="mb-5">
          <CardHeader><CardTitle>Signed in as</CardTitle></CardHeader>
          <CardBody>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <span className="font-medium">{p.username}</span>
              <Badge tone="accent">{p.role}</Badge>
              <span className="text-mutedfg">
                tenancy: {p.hatcheryId ?? "all hatcheries"}</span>
            </div>
          </CardBody>
        </Card>
      )}

      <Note tone="warn">
        The token issuer on this build is a development stub. A deployment binds it to the
        organisation&apos;s identity provider; no security assessment or certification has been
        carried out on this build, and none is claimed.
      </Note>

      <Card className="mt-5">
        <CardHeader><CardTitle>Role matrix</CardTitle>
          <CardDesc>Tenancy is checked separately from role: an operator with a valid token still cannot read another hatchery.</CardDesc></CardHeader>
        <CardBody>
          <Table>
            <thead><tr><Th className="w-40">Role</Th><Th>Can</Th><Th>Cannot</Th></tr></thead>
            <tbody>
              {ROLES.map((r) => (
                <tr key={r.role}>
                  <Td className="align-top"><Badge tone="neutral">{r.role}</Badge></Td>
                  <Td className="align-top">
                    <ul className="space-y-1 text-xs text-mutedfg">
                      {r.can.map((c) => <li key={c}>· {c}</li>)}</ul></Td>
                  <Td className="align-top">
                    <ul className="space-y-1 text-xs text-mutedfg">
                      {r.cannot.map((c) => <li key={c}>· {c}</li>)}</ul></Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </CardBody>
      </Card>
    </>
  );
}
