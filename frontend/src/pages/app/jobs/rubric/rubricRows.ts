// The rubric editor's rows and how they turn into the payload of PUT /api/rubrics/:id.
import { fromPercentInput, toPercentInput } from "../../../../utils/weights";

export const LEVELS = [1, 2, 3, 4, 5] as const;
export const GENERIC_ANCHORS = [
  "No relevant evidence is found.",
  "Weak or indirect evidence; claims are stated without detail.",
  "Some relevant evidence with limited depth or scope.",
  "Clear, specific evidence of solid work in this area.",
  "Strong, specific and verifiable evidence of sustained, high-quality work in this area.",
];

export type RubricDimension = {
  key: string;
  name: string;
  description: string;
  weight: number;
  must_have?: boolean;
  evidence_sources?: string[];
  anchors?: Array<{ level: number; description: string }>;
};

export type Rubric = {
  id: number;
  job_id?: number;
  version: number;
  status: "generating" | "draft" | "approved" | "failed";
  source?: string | null;
  is_current?: boolean;
  approved_by?: string | null;
  approved_at?: string | null;
  created_at?: string | null;
  error?: string | null;
  warnings?: string[];
  notes?: string[];
  dimensions: RubricDimension[];
  job_status?: string | null;
  job_kind?: string | null;
  queue_position?: number | null;
};

export type RubricSummary = { id: number; version: number; status: Rubric["status"]; source?: string | null; created_at?: string | null };

export type Row = {
  key: string;
  name: string;
  description: string;
  /** The weight as typed, in percent; the server stores it as a fraction. */
  weight: string;
  must_have: boolean;
  evidence_sources: string[];
  anchors: string[];
};

const slug = (value: string) => value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");

export function toRows(dimensions: readonly RubricDimension[]): Row[] {
  return dimensions.map((d) => ({
    key: d.key,
    name: d.name,
    description: d.description,
    weight: toPercentInput(d.weight),
    must_have: !!d.must_have,
    evidence_sources: d.evidence_sources ?? [],
    anchors: LEVELS.map((level) => d.anchors?.find((a) => a.level === level)?.description ?? ""),
  }));
}

export function newRow(): Row {
  return { key: "", name: "", description: "", weight: "10", must_have: false, evidence_sources: ["cv"], anchors: [...GENERIC_ANCHORS] };
}

/** The sum of the weights, in percent. */
export function weightTotal(rows: readonly Pick<Row, "weight">[]): number {
  return rows.reduce((sum, r) => sum + (Number.parseFloat(r.weight) || 0), 0);
}

export function toPayload(rows: readonly Row[], notes: readonly string[] = []) {
  return {
    dimensions: rows.map((r, i) => ({
      key: r.key || slug(r.name) || `dimension_${i + 1}`,
      name: r.name.trim(),
      description: r.description.trim(),
      weight: fromPercentInput(r.weight),
      must_have: r.must_have,
      evidence_sources: r.evidence_sources,
      anchors: LEVELS.map((level, j) => ({ level, description: r.anchors[j].trim() })),
    })),
    notes: [...notes],
  };
}

export type RowChange = "name" | "description" | "weight" | "must-have" | "sources" | "levels";

/** What a row changes against the saved version, so the edits stay visible until they are saved.
 *  A row with no saved counterpart is new. */
export function rowChanges(row: Row, saved: Row | undefined): RowChange[] | "new" {
  if (!saved) return "new";
  const out: RowChange[] = [];
  if (row.name !== saved.name) out.push("name");
  if (row.description !== saved.description) out.push("description");
  if ((Number.parseFloat(row.weight) || 0) !== (Number.parseFloat(saved.weight) || 0)) out.push("weight");
  if (row.must_have !== saved.must_have) out.push("must-have");
  if ([...row.evidence_sources].sort().join() !== [...saved.evidence_sources].sort().join()) out.push("sources");
  if (row.anchors.some((a, i) => a !== saved.anchors[i])) out.push("levels");
  return out;
}

export function toggle<T>(list: readonly T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}
