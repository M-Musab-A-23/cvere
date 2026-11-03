export default function Spinner({ label }) {
  return (
    <>
      <span className="spinner" aria-hidden="true" />
      {label && <span className="visually-hidden">{label}</span>}
    </>
  );
}

export function Loading({ children = "Loading…" }) {
  return (
    <div className="loading" role="status">
      <Spinner />
      <span>{children}</span>
    </div>
  );
}
