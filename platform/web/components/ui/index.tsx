"use client";

import { cn } from "@/lib/utils";
import * as React from "react";

/* Primitives in the shadcn idiom: plain components, copied in and owned here. */

export function Card({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("rounded-lg border border-border bg-white", className)} {...p} />;
}
export function CardHeader({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("border-b border-border px-5 py-3.5", className)} {...p} />;
}
export function CardTitle({ className, ...p }: React.HTMLAttributes<HTMLHeadingElement>) {
  return <h3 className={cn("text-sm font-semibold text-fg", className)} {...p} />;
}
export function CardDesc({ className, ...p }: React.HTMLAttributes<HTMLParagraphElement>) {
  return <p className={cn("mt-1 text-xs text-mutedfg", className)} {...p} />;
}
export function CardBody({ className, ...p }: React.HTMLAttributes<HTMLDivElement>) {
  return <div className={cn("px-5 py-4", className)} {...p} />;
}

type ButtonProps = React.ButtonHTMLAttributes<HTMLButtonElement> & {
  variant?: "primary" | "ghost" | "outline";
  size?: "sm" | "md";
};
export function Button({ className, variant = "primary", size = "md", ...p }: ButtonProps) {
  return (
    <button
      className={cn(
        "inline-flex items-center justify-center gap-1.5 rounded-md font-medium transition-colors",
        "focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-accent",
        "disabled:pointer-events-none disabled:opacity-50",
        size === "sm" ? "h-8 px-2.5 text-xs" : "h-9 px-3.5 text-sm",
        variant === "primary" && "bg-accent text-white hover:bg-accent/90",
        variant === "outline" && "border border-border bg-white text-fg hover:bg-muted",
        variant === "ghost" && "text-mutedfg hover:bg-muted hover:text-fg",
        className,
      )}
      {...p}
    />
  );
}

export function Input({ className, ...p }: React.InputHTMLAttributes<HTMLInputElement>) {
  return (
    <input
      className={cn(
        "h-9 w-full rounded-md border border-border bg-white px-3 text-sm text-fg",
        "placeholder:text-mutedfg focus:outline focus:outline-2 focus:outline-offset-0 focus:outline-accent",
        className,
      )}
      {...p}
    />
  );
}

export function Select({ className, ...p }: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-9 w-full rounded-md border border-border bg-white px-2.5 text-sm text-fg",
        "focus:outline focus:outline-2 focus:outline-accent",
        className,
      )}
      {...p}
    />
  );
}

export function Label({ className, ...p }: React.LabelHTMLAttributes<HTMLLabelElement>) {
  return <label className={cn("mb-1.5 block text-xs font-medium text-fg", className)} {...p} />;
}

type Tone = "neutral" | "good" | "warn" | "bad" | "accent";
export function Badge({ tone = "neutral", className, ...p }:
  React.HTMLAttributes<HTMLSpanElement> & { tone?: Tone }) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded px-1.5 py-0.5 text-[11px] font-medium ring-1 ring-inset",
        tone === "neutral" && "bg-muted text-mutedfg ring-border",
        tone === "good" && "bg-good/10 text-good ring-good/25",
        tone === "warn" && "bg-warn/10 text-warn ring-warn/25",
        tone === "bad" && "bg-bad/10 text-bad ring-bad/25",
        tone === "accent" && "bg-accent/10 text-accent ring-accent/25",
        className,
      )}
      {...p}
    />
  );
}

/** Provenance is shown at row level, never as a dataset-wide claim. */
export function ProvenanceBadge({ value }: { value: string }) {
  const map: Record<string, { tone: Tone; label: string }> = {
    real: { tone: "good", label: "REAL" },
    synthetic: { tone: "warn", label: "SYNTHETIC" },
    imported_published: { tone: "accent", label: "PUBLISHED" },
  };
  const m = map[value] ?? { tone: "neutral" as Tone, label: value.toUpperCase() };
  return <Badge tone={m.tone}>{m.label}</Badge>;
}

export function Table({ className, ...p }: React.TableHTMLAttributes<HTMLTableElement>) {
  return (
    <div className="overflow-x-auto">
      <table className={cn("w-full border-collapse text-sm", className)} {...p} />
    </div>
  );
}
export function Th({ className, ...p }: React.ThHTMLAttributes<HTMLTableCellElement>) {
  return (
    <th
      className={cn(
        "border-b border-border px-3 py-2 text-left text-xs font-medium text-mutedfg",
        className,
      )}
      scope="col"
      {...p}
    />
  );
}
export function Td({ className, ...p }: React.TdHTMLAttributes<HTMLTableCellElement>) {
  return <td className={cn("border-b border-border px-3 py-2 text-fg", className)} {...p} />;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 py-8 text-sm text-mutedfg" role="status">
      <span className="h-3.5 w-3.5 animate-spin rounded-full border-2 border-border border-t-accent" />
      {label}…
    </div>
  );
}

export function Empty({ title, hint }: { title: string; hint?: string }) {
  return (
    <div className="rounded-md border border-dashed border-border px-5 py-10 text-center">
      <p className="text-sm font-medium text-fg">{title}</p>
      {hint && <p className="mx-auto mt-1 max-w-md text-xs text-mutedfg">{hint}</p>}
    </div>
  );
}

export function ErrorBox({ error }: { error: unknown }) {
  const msg = error instanceof Error ? error.message : String(error);
  return (
    <div className="rounded-md border border-bad/30 bg-bad/5 px-4 py-3" role="alert">
      <p className="text-sm font-medium text-bad">Request failed</p>
      <p className="mt-1 break-words text-xs text-bad/90">{msg}</p>
      <p className="mt-2 text-xs text-mutedfg">
        Start the API with <code className="rounded bg-muted px-1">uvicorn services.api.main:app</code>.
      </p>
    </div>
  );
}

export function Note({ children, tone = "neutral" }: { children: React.ReactNode; tone?: Tone }) {
  return (
    <div
      className={cn(
        "rounded-md border px-4 py-3 text-xs leading-relaxed",
        tone === "warn" && "border-warn/30 bg-warn/5 text-fg",
        tone === "accent" && "border-accent/30 bg-accent/5 text-fg",
        tone === "neutral" && "border-border bg-muted text-mutedfg",
      )}
    >
      {children}
    </div>
  );
}

export function Stat({ label, value, hint, tone }:
  { label: string; value: React.ReactNode; hint?: string; tone?: Tone }) {
  return (
    <Card>
      <CardBody>
        <p className="text-xs text-mutedfg">{label}</p>
        <p className={cn("mt-1 text-2xl font-semibold tabular-nums",
          tone === "bad" && "text-bad", tone === "good" && "text-good",
          tone === "warn" && "text-warn", !tone && "text-fg")}>{value}</p>
        {hint && <p className="mt-1 text-xs text-mutedfg">{hint}</p>}
      </CardBody>
    </Card>
  );
}

export function PageHeader({ title, lead, actions }:
  { title: string; lead?: string; actions?: React.ReactNode }) {
  return (
    <header className="mb-6 flex flex-wrap items-start justify-between gap-3">
      <div>
        <h1 className="text-xl font-semibold tracking-tight text-fg">{title}</h1>
        {lead && <p className="mt-1 max-w-3xl text-sm text-mutedfg">{lead}</p>}
      </div>
      {actions}
    </header>
  );
}

/** CSV export from any array of records. */
export function exportCsv<T extends object>(filename: string, rows: T[]) {
  if (!rows.length) return;
  const cols = Object.keys(rows[0]) as (keyof T & string)[];
  const esc = (v: unknown) => {
    const s = v === null || v === undefined ? "" : String(v);
    return /[",\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const csv = [cols.join(","), ...rows.map((r) => cols.map((c) => esc(r[c])).join(","))].join("\n");
  const url = URL.createObjectURL(new Blob([csv], { type: "text/csv" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}
