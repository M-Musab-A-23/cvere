import { Search } from "../../../components/ui/Search";

type Props = { value: string; onChange: (value: string) => void };

/** Filters the cards on the page by candidate code or the text of a gap. Nothing is sent to the
 *  server. */
export function BoardSearch({ value, onChange }: Props) {
  return (
    <Search
      aria-label="Search candidates by code or gap"
      placeholder="Search by code or gap, for example CV-000012"
      value={value}
      onChange={(e) => onChange(e.target.value)}
      className="w-full min-w-0 sm:w-[340px]"
    />
  );
}
