/** What an empty lane says, so a lane with no cards is not mistaken for one that is still loading. */
export function EmptyLane({ filtered, note }: { filtered?: boolean; note?: string }) {
  return (
    <div className="rounded-lg border border-dashed border-line-subtle px-ds-sm py-ds-md text-center">
      <p className="text-label-m text-ink-secondary">{filtered ? "No candidates match" : "No candidates here"}</p>
      {note && !filtered && <p className="mt-1 text-label-s text-ink-muted">{note}</p>}
    </div>
  );
}
