import { useCallback, useEffect, useState } from "react";

// Runs an API call on mount (and when deps change). `reload` refetches without clearing data.
export default function useLoad(fn, deps = []) {
  const [state, setState] = useState({ data: null, error: null, loading: true });

  const run = useCallback(() => {
    let cancelled = false;
    fn()
      .then((data) => !cancelled && setState({ data, error: null, loading: false }))
      .catch((error) => !cancelled && setState((s) => ({ ...s, error, loading: false })));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  useEffect(() => {
    setState((s) => ({ ...s, loading: true }));
    return run();
  }, [run]);

  return { ...state, reload: run };
}
