"use client";

import { useRouter } from "next/navigation";
import * as React from "react";
import { login, type Role } from "@/lib/api";
import { Button, Card, CardBody, CardHeader, CardTitle, CardDesc, Input, Label, Note, Select } from "@/components/ui";

const ROLES: { value: Role; label: string; scoped: boolean }[] = [
  { value: "administrator", label: "Administrator", scoped: false },
  { value: "data_steward", label: "Data steward", scoped: false },
  { value: "researcher", label: "Researcher", scoped: false },
  { value: "laboratory", label: "Laboratory", scoped: true },
  { value: "hatchery_operator", label: "Hatchery operator", scoped: true },
];

export default function LoginPage() {
  const router = useRouter();
  const [username, setUsername] = React.useState("researcher");
  const [role, setRole] = React.useState<Role>("researcher");
  const [hatchery, setHatchery] = React.useState("");
  const [busy, setBusy] = React.useState(false);
  const [err, setErr] = React.useState<string | null>(null);

  const scoped = ROLES.find((r) => r.value === role)?.scoped ?? false;

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setErr(null);
    if (!username.trim()) return setErr("A username is required.");
    if (scoped && !hatchery.trim())
      return setErr("This role is scoped to one hatchery, so a hatchery id is required.");
    setBusy(true);
    try {
      await login(username.trim(), role, scoped ? hatchery.trim() : null);
      router.push("/");
    } catch (e2) {
      setErr(e2 instanceof Error ? e2.message : String(e2));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex min-h-screen items-center justify-center p-4">
      <Card className="w-full max-w-md">
        <CardHeader>
          <CardTitle>Sign in to Hatchery Intelligence</CardTitle>
          <CardDesc>Development token issuer. A deployment binds this to a real identity provider.</CardDesc>
        </CardHeader>
        <CardBody>
          <form onSubmit={submit} className="space-y-4">
            <div>
              <Label htmlFor="u">Username</Label>
              <Input id="u" value={username} onChange={(e) => setUsername(e.target.value)} autoComplete="username" />
            </div>
            <div>
              <Label htmlFor="r">Role</Label>
              <Select id="r" value={role} onChange={(e) => setRole(e.target.value as Role)}>
                {ROLES.map((r) => <option key={r.value} value={r.value}>{r.label}</option>)}
              </Select>
            </div>
            {scoped && (
              <div>
                <Label htmlFor="h">Hatchery id</Label>
                <Input id="h" value={hatchery} onChange={(e) => setHatchery(e.target.value)} placeholder="H1" />
                <p className="mt-1 text-[11px] text-mutedfg">
                  This role may only read and write its own hatchery.
                </p>
              </div>
            )}
            {err && <p className="text-xs text-bad" role="alert">{err}</p>}
            <Button type="submit" disabled={busy} className="w-full">
              {busy ? "Signing in…" : "Sign in"}
            </Button>
          </form>
          <div className="mt-4">
            <Note>
              No password is collected: this issuer exists so the role and tenancy rules can be
              exercised end to end. It must be replaced before any deployment.
            </Note>
          </div>
        </CardBody>
      </Card>
    </div>
  );
}
