"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import * as React from "react";
import { cn } from "@/lib/utils";
import { principal, logout, type Principal } from "@/lib/api";
import { Badge } from "@/components/ui";

const NAV: { group: string; items: { href: string; label: string }[] }[] = [
  {
    group: "Overview",
    items: [
      { href: "/", label: "Dashboard" },
      { href: "/system", label: "System status" },
    ],
  },
  {
    group: "Hatchery data",
    items: [
      { href: "/hatcheries", label: "Hatcheries" },
      { href: "/batches", label: "Batches" },
      { href: "/observations", label: "Observations" },
      { href: "/upload", label: "Data upload" },
      { href: "/ingestion", label: "Ingestion history" },
      { href: "/quality", label: "Data quality" },
    ],
  },
  {
    group: "Research",
    items: [
      { href: "/eligibility", label: "Temporal eligibility" },
      { href: "/partitions", label: "Partition check" },
      { href: "/vibriosis", label: "Vibriosis research" },
      { href: "/amr", label: "AMR / MDR analysis" },
      { href: "/ood", label: "OOD research" },
      { href: "/benchmark", label: "Benchmark correction" },
      { href: "/simulation", label: "Seed sweep" },
      { href: "/experiments", label: "Experiment registry" },
    ],
  },
  {
    group: "Decision support",
    items: [
      { href: "/decision", label: "Decision support" },
      { href: "/inspection", label: "Inspection process" },
      { href: "/models", label: "Model registry" },
      { href: "/models/survival", label: "Survival candidate" },
    ],
  },
  {
    group: "Governance",
    items: [
      { href: "/audit", label: "Audit log" },
      { href: "/reports", label: "Reports" },
      { href: "/users", label: "Users & roles" },
      { href: "/settings", label: "Settings" },
    ],
  },
];

export function Shell({ children }: { children: React.ReactNode }) {
  const path = usePathname();
  const [p, setP] = React.useState<Principal | null>(null);
  const [open, setOpen] = React.useState(false);

  React.useEffect(() => setP(principal()), [path]);

  if (path === "/login") return <>{children}</>;

  return (
    <div className="flex min-h-screen">
      <a href="#main" className="sr-only focus:not-sr-only focus:absolute focus:z-50 focus:m-2 focus:rounded focus:bg-white focus:px-3 focus:py-2 focus:text-sm">
        Skip to content
      </a>

      <aside
        className={cn(
          "fixed inset-y-0 left-0 z-40 w-60 shrink-0 overflow-y-auto border-r border-border bg-white transition-transform lg:static lg:translate-x-0",
          open ? "translate-x-0" : "-translate-x-full",
        )}
      >
        <div className="border-b border-border px-4 py-4">
          <p className="text-sm font-semibold text-fg">Hatchery Intelligence</p>
          <p className="mt-0.5 text-[11px] text-mutedfg">Research platform · v2.0.0-alpha</p>
        </div>
        <nav className="px-2 py-3" aria-label="Main">
          {NAV.map((g) => (
            <div key={g.group} className="mb-3">
              <p className="px-2 pb-1 text-[10px] font-semibold uppercase tracking-wide text-mutedfg">
                {g.group}
              </p>
              {g.items.map((i) => (
                <Link
                  key={i.href}
                  href={i.href}
                  onClick={() => setOpen(false)}
                  aria-current={path === i.href ? "page" : undefined}
                  className={cn(
                    "block rounded px-2 py-1.5 text-[13px]",
                    path === i.href
                      ? "bg-accent/10 font-medium text-accent"
                      : "text-mutedfg hover:bg-muted hover:text-fg",
                  )}
                >
                  {i.label}
                </Link>
              ))}
            </div>
          ))}
        </nav>
      </aside>

      <div className="flex min-w-0 flex-1 flex-col">
        <header className="flex items-center justify-between gap-3 border-b border-border bg-white px-4 py-2.5 lg:px-8">
          <button
            className="rounded border border-border px-2 py-1 text-xs lg:hidden"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
          >
            Menu
          </button>
          <div className="flex items-center gap-2">
            <Badge tone="warn">SCORING DISABLED</Badge>
            <span className="hidden text-[11px] text-mutedfg sm:inline">
              no validated model — the system abstains
            </span>
          </div>
          <div className="flex items-center gap-3 text-xs">
            {p ? (
              <>
                <span className="text-mutedfg">
                  {p.username} · {p.role.replace(/_/g, " ")}
                  {p.hatcheryId ? ` · ${p.hatcheryId}` : ""}
                </span>
                <Link
                  href="/login"
                  onClick={() => logout()}
                  className="rounded border border-border px-2 py-1 hover:bg-muted"
                >
                  Sign out
                </Link>
              </>
            ) : (
              <Link href="/login" className="rounded border border-border px-2 py-1 hover:bg-muted">
                Sign in
              </Link>
            )}
          </div>
        </header>
        <main id="main" className="min-w-0 flex-1 px-4 py-6 lg:px-8">
          {children}
        </main>
      </div>
    </div>
  );
}
