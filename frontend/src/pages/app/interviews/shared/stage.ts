import type { PlanDimension, StageDraft } from "./types";

/** A new stage starts with the dimensions whose evidence comes from interviews. */
export function emptyStage(dimensions: readonly PlanDimension[]): StageDraft {
  return {
    name: "",
    duration_minutes: 60,
    dimension_keys: dimensions.filter((d) => d.interview).map((d) => d.key),
    interviewer_ids: [],
  };
}

/** Why the stage cannot be saved yet, or null. The server checks the same rules. */
export function stageProblem(stage: StageDraft, [min, max]: readonly [number, number] = [15, 180]): string | null {
  if (!stage.name.trim()) return "Give the stage a name.";
  const minutes = Number(stage.duration_minutes);
  if (!Number.isInteger(minutes) || minutes < min || minutes > max) return `The duration must be ${min} to ${max} minutes.`;
  if (stage.dimension_keys.length === 0) return "Choose at least one dimension.";
  if (stage.interviewer_ids.length === 0) return "Choose at least one interviewer.";
  return null;
}

export function toggleItem<T>(list: readonly T[], value: T): T[] {
  return list.includes(value) ? list.filter((v) => v !== value) : [...list, value];
}
