export default function useLoad<T>(
  fn: () => Promise<T>,
  deps?: unknown[]
): {
  data: T | null;
  error: (Error & { status?: number }) | null;
  loading: boolean;
  reload: () => void;
  retry: () => void;
};
