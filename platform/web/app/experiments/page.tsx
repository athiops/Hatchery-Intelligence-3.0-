"use client";

import Link from "next/link";
import { useApi, Async } from "@/components/fetcher";
import {
  Badge, Card, CardBody, CardHeader, CardTitle, CardDesc, Note, PageHeader, Table, Td, Th,
} from "@/components/ui";

interface Experiment { key: string; file: string; available: boolean;
  size_bytes: number; has_manifest: boolean }

const ROUTE: Record<string, string> = {
  ha2023: "/amr", ood: "/ood", benchmark: "/benchmark", seed_sweep: "/simulation",
};

export default function ExperimentsPage() {
  const e = useApi<Experiment[]>("/api/v1/research/experiments");
  return (
    <>
      <PageHeader title="Experiment registry"
        lead="Every result traces to its inputs. A run writes a manifest carrying input hashes, the seed, package versions and the git commit." />
      <Async state={e} label="Listing experiments">
        {(list) => (
          <>
            <Card>
              <CardHeader><CardTitle>Completed runs</CardTitle>
                <CardDesc>Result files under experiments/results/.</CardDesc></CardHeader>
              <CardBody>
                <Table>
                  <thead><tr><Th>Experiment</Th><Th>Result file</Th>
                    <Th className="text-right">Size</Th><Th>Manifest</Th><Th>State</Th></tr></thead>
                  <tbody>
                    {list.map((x) => (
                      <tr key={x.key}>
                        <Td>{ROUTE[x.key]
                          ? <Link href={ROUTE[x.key]} className="text-accent hover:underline">{x.key}</Link>
                          : x.key}</Td>
                        <Td className="font-mono text-xs">{x.file}</Td>
                        <Td className="text-right tabular-nums text-mutedfg">
                          {(x.size_bytes / 1024).toFixed(1)} kB</Td>
                        <Td>{x.has_manifest
                          ? <Badge tone="good">recorded</Badge>
                          : <Badge tone="warn">missing</Badge>}</Td>
                        <Td>{x.available
                          ? <Badge tone="good">available</Badge>
                          : <Badge tone="neutral">not run</Badge>}</Td>
                      </tr>
                    ))}
                  </tbody>
                </Table>
              </CardBody>
            </Card>
            <Note tone="neutral">
              A manifest records a missing input as null rather than omitting it, so an incomplete
              manifest is visible rather than silent.
            </Note>
          </>
        )}
      </Async>
    </>
  );
}
