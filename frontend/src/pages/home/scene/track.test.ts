import { describe, expect, it } from "vitest";
import { type Pose, clamp, progressFromScroll, samplePose, scrollOffsetForStep, smoothstep, stepAt } from "./track";

const pose = (x: number, o: number): Pose => ({ p: [x, 0, 0], r: [0, 0, 0], s: 1, o, tone: 0, v: [0, x / 10, 0] });

describe("track maths", () => {
  it("smoothstep eases in and out and stays inside 0..1", () => {
    expect(smoothstep(-1)).toBe(0);
    expect(smoothstep(2)).toBe(1);
    expect(smoothstep(0.5)).toBe(0.5);
    expect(smoothstep(0.1)).toBeLessThan(0.1);
  });

  it("returns each step's own pose on a whole number and blends between", () => {
    const frames = [pose(0, 0), pose(10, 1), pose(20, 1)];
    expect(samplePose(frames, 0).p[0]).toBe(0);
    expect(samplePose(frames, 1).p[0]).toBe(10);
    expect(samplePose(frames, 2).p[0]).toBe(20);
    expect(samplePose(frames, 0.5).p[0]).toBeCloseTo(5);
    expect(samplePose(frames, 0.5).o).toBeCloseTo(0.5);
    expect(samplePose(frames, 0.5).v[1]).toBeCloseTo(0.5);
  });

  it("holds the first and last pose outside the range", () => {
    const frames = [pose(0, 0), pose(10, 1)];
    expect(samplePose(frames, -3).p[0]).toBe(0);
    expect(samplePose(frames, 9).p[0]).toBe(10);
  });

  it("maps scroll to six steps and back", () => {
    expect(progressFromScroll(0, 1000)).toBe(0);
    expect(progressFromScroll(-500, 1000)).toBeCloseTo(2.5);
    expect(progressFromScroll(-5000, 1000)).toBe(5);
    expect(progressFromScroll(300, 1000)).toBe(0);
    expect(progressFromScroll(-10, 0)).toBe(0);
    for (let step = 0; step < 6; step++) {
      expect(stepAt(progressFromScroll(-scrollOffsetForStep(step, 2500), 2500))).toBe(step);
    }
  });

  it("picks the nearest step", () => {
    expect(stepAt(0.49)).toBe(0);
    expect(stepAt(0.51)).toBe(1);
    expect(stepAt(9)).toBe(5);
    expect(clamp(7, 0, 5)).toBe(5);
  });
});
