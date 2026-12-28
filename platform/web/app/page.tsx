"use client";

import Link from "next/link";
import { useApi, Async } from "@/components/fetcher";
import {
  Card, CardBody, CardHeader, CardTitle, CardDesc, Stat, Badge, Note, PageHeader,
} from "@/components/ui";
import type { SystemStatus } from "@/lib/api";

interface Experiment { key: string; file: string; available: boolean; has_manifest: boolean }
interface Ha { extraction: { isolates: number; isolate_agent_rows: number };
  validation: { passed: number; total: number };
  mdr: Record<string, { mdr: number; isolates: number }> }

export default function Dashboard() {
  const status = useApi<SystemStatus>("/api/v1/system/status");
  const exps = useApi<Experiment[]>("/api/v1/research/experiments");
  const ha = useApi<Ha>("/api/v1/research/ha2023");

  return (
    <>
      <PageHeader
        title="Dashboard"
        lead="A research platform for hatchery disease and antimicrobial resistance studies. The eligibility and data-integrity engine is the product; predictive models are an optional module that is not currently present."
      />

      <Async state={status} label="Reading system status">
        {(s) => (
          <Note tone="warn">
            <strong className="font-semibold">{s.statement}</strong>
            {s.first_unmet_condition && (
              <> The first unmet condition is <code className="rounded bg-white px-1">{s.first_unmet_condition}</code>.{" "}
              <Link href="/system" className="underline">See all gate A conditions.</Link></>
            )}
          </Note>
        )}
      </Async>

      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Async state={ha} label="Reading AMR results">
          {(d) => (
            <>
              <Stat label="Published isolates (Ha 2023)" value={d.extraction.isolates}
                    hint="real, isolate-level susceptibility" />
              <Stat label="Isolate–agent observations" value={d.extraction.isolate_agent_rows}
                    hint="zero unparsed cells" />
              <Stat label="MDR, resistant-only rule"
                    value={`${d.mdr.resistant_only.mdr}/${d.mdr.resistant_only.isolates}`}
                    tone="bad" hint="≥1 agent in ≥3 classes" />
              <Stat label="Published figures reproduced"
                    value={`${d.validation.passed}/${d.validation.total}`} tone="warn"
                    hint="two discrepancies unresolved" />
            </>
          )}
        </Async>
      </div>

      <div className="mt-6 grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Completed experiments</CardTitle>
            <CardDesc>Results are read from the backend, never hardcoded in this page.</CardDesc>
          </CardHeader>
          <CardBody>
            <Async state={exps} label="Listing experiments">
              {(list) => (
                <ul className="space-y-2">
                  {list.map((e) => (
                    <li key={e.key} className="flex items-center justify-between text-sm">
                      <Link href={`/${{ ha2023: "amr", ood: "ood", benchmark: "benchmark", seed_sweep: "simulation" }[e.key] ?? ""}`}
                            className="text-accent hover:underline">{e.file}</Link>
                      <span className="flex gap-1.5">
                        <Badge tone={e.available ? "good" : "neutral"}>
                          {e.available ? "available" : "not run"}
                        </Badge>
                        {e.has_manifest && <Badge tone="accent">manifest</Badge>}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </Async>
          </CardBody>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>What this system will not do</CardTitle>
            <CardDesc>Constraints held by the API surface, not by convention.</CardDesc>
          </CardHeader>
          <CardBody>
            <ul className="space-y-2 text-sm text-mutedfg">
              <li>· It issues no disease probability while gate A is closed.</li>
              <li>· An abstention is returned as a reason and a resolving condition, never as zero risk.</li>
              <li>· No endpoint returns a diagnosis, antibiotic, or dose at any role.</li>
              <li>· Synthetic and published rows keep their provenance through every join and export.</li>
            </ul>
          </CardBody>
        </Card>
      </div>
    </>
  );
}
