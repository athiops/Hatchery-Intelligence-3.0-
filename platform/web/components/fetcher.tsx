"use client";

import * as React from "react";
import { api } from "@/lib/api";
import { Spinner, ErrorBox } from "@/components/ui";

/** Small data-fetching wrapper giving every page real loading and error states. */
export function useApi<T>(path: string | null, deps: unknown[] = []) {
  const [data, setData] = React.useState<T | null>(null);
  const [error, setError] = React.useState<unknown>(null);
  const [loading, setLoading] = React.useState(Boolean(path));

  const reload = React.useCallback(() => {
    if (!path) return;
    setLoading(true);
    setError(null);
    api<T>(path)
      .then((d) => setData(d))
      .catch((e) => setError(e))
      .finally(() => setLoading(false));
  }, [path]);

  React.useEffect(reload, [reload, ...deps]); // eslint-disable-line react-hooks/exhaustive-deps
  return { data, error, loading, reload };
}

export function Async<T>({ state, children, label }: {
  state: { data: T | null; error: unknown; loading: boolean };
  children: (d: T) => React.ReactNode;
  label?: string;
}) {
  if (state.loading) return <Spinner label={label} />;
  if (state.error) return <ErrorBox error={state.error} />;
  if (!state.data) return null;
  return <>{children(state.data)}</>;
}
