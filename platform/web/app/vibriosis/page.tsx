"use client";

import Link from "next/link";
import { PageHeader, Card, CardBody, CardHeader, CardTitle, CardDesc, Badge, Note, Table, Td, Th } from "@/components/ui";

const PROTOCOL = [
  ["Primary endpoint", "First clinically confirmed vibriosis episode in a batch, confirmed by culture and reviewed by a clinician"],
  ["Horizons", "24, 48 and 72 hours, pre-registered, reported together rather than selected after the fact"],
  ["Eligibility", "Pre-onset only, under the temporal contract; one decision opportunity per batch per instant"],
  ["Splits", "Leave-one-tank-out and rolling-origin, with a seven-day gap between train and test"],
  ["Validation", "Internal first, then external at an independent hatchery; neither substitutes for the other"],
  ["Sample size", "500–1,420 decision points and 114–175 episodes for a ±0.05 AUC interval (Hanley–McNeil), before clustering"],
  ["Clustering", "Below five hatcheries the cluster bootstrap is anti-conservative; interval width is reported with the cluster count"],
  ["Comparators", "Persistence and a trend-aware drift baseline, not a null model"],
  ["Calibration", "Reported with discrimination; a well-ranked, badly-calibrated score is not deployable"],
  ["Abstention", "Gates A, B and C, with every abstention logged and its resolving condition stated"],
];

export default function VibriosisPage() {
  return (
    <>
      <PageHeader title="Vibriosis prediction"
        lead="No vibriosis model exists. This page states the protocol that a model would have to satisfy, and what is still missing before one can be fitted." />

      <Note tone="warn">
        <Badge tone="warn">NO MODEL</Badge>{" "}
        <strong>The platform returns no vibriosis probability.</strong> No model has been trained,
        because no eligible pre-onset dataset exists. Scoring is refused at Gate A rather than
        answered with a number that has no basis. See{" "}
        <Link href="/decision" className="text-accent hover:underline">Decision support</Link>{" "}
        for what the API returns instead.
      </Note>

      <Card className="mt-5">
        <CardHeader><CardTitle>Preregisterable protocol</CardTitle>
          <CardDesc>Proposed, not executed. Nothing on this page reports a measured result.</CardDesc></CardHeader>
        <CardBody>
          <Table>
            <thead><tr><Th className="w-48">Element</Th><Th>Specification</Th></tr></thead>
            <tbody>
              {PROTOCOL.map(([k, v]) => (
                <tr key={k}><Td className="align-top font-medium">{k}</Td>
                  <Td className="text-mutedfg">{v}</Td></tr>
              ))}
            </tbody>
          </Table>
        </CardBody>
      </Card>

      <div className="mt-5 grid gap-5 lg:grid-cols-2">
        <Card>
          <CardHeader><CardTitle>What is missing</CardTitle></CardHeader>
          <CardBody>
            <ul className="space-y-2 text-sm text-mutedfg">
              <li>· <strong className="text-fg">Onset times.</strong> No record in Version 1 carries a
                clinically confirmed onset instant, so no outcome can be defined.</li>
              <li>· <strong className="text-fg">Availability times.</strong> Without them, a record
                cannot be shown to precede the decision it would inform.</li>
              <li>· <strong className="text-fg">Episode count.</strong> Six tanks cannot supply the
                114–175 episodes the interval width requires.</li>
              <li>· <strong className="text-fg">Independent sites.</strong> One hatchery gives no
                external validation and no usable cluster count.</li>
            </ul>
          </CardBody>
        </Card>
        <Card>
          <CardHeader><CardTitle>What can be delivered now</CardTitle></CardHeader>
          <CardBody>
            <ul className="space-y-2 text-sm text-mutedfg">
              <li>· <Link href="/quality" className="text-accent hover:underline">Data quality reporting</Link>{" "}
                — completeness, unit conflicts, duplicates and availability lag.</li>
              <li>· <Link href="/eligibility" className="text-accent hover:underline">Eligibility verdicts</Link>{" "}
                — auditable admissibility per batch per instant.</li>
              <li>· <Link href="/amr" className="text-accent hover:underline">Resistance phenotype analysis</Link>{" "}
                — on the 34 published isolates, with their provenance.</li>
              <li>· <Link href="/benchmark" className="text-accent hover:underline">Corrected survival benchmark</Link>{" "}
                — reproduced, then corrected.</li>
            </ul>
          </CardBody>
        </Card>
      </div>

      <div className="mt-5">
        <Note>
          A protocol is not a result. Registering it before data collection is what keeps the
          horizon, the comparator and the split from being chosen once the answer is known.
        </Note>
      </div>
    </>
  );
}
