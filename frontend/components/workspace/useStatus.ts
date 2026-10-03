import { useCallback, useState } from "react";

export type Run = <T>(label: string, work: () => Promise<T>, failure: string) => Promise<T | undefined>;

/** La franja de "procesando" y la de error, con un `run` que las maneja alrededor de cada acción. */
export function useStatus() {
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");

  const run: Run = useCallback(async (label, work, failure) => {
    if (label) setBusy(label);
    setError("");
    try {
      return await work();
    } catch (err) {
      setError(err instanceof Error ? err.message : failure);
      return undefined;
    } finally {
      if (label) setBusy("");
    }
  }, []);

  return { busy, setBusy, error, setError, run };
}
