import type { CollisionDetection } from "@dnd-kit/core";
import { describe, expect, it } from "vitest";
import { laneCollision } from "./dnd";

type Args = Parameters<CollisionDetection>[0];

const rect = (left: number, top: number, width: number, height: number) => ({ left, top, width, height, right: left + width, bottom: top + height });

// Two lanes side by side; the card sits at the right edge of the first, so it also overlaps the
// second by more than it overlaps nothing else.
const lanes = new Map([
  ["screened", rect(0, 0, 232, 600)],
  ["shortlisted", rect(240, 0, 232, 600)],
]);
const containers = [...lanes.keys()].map((id) => ({ id })) as unknown as Args["droppableContainers"];

function args(card: ReturnType<typeof rect>, initial = rect(20, 40, 190, 170), pointer: Args["pointerCoordinates"] = null): Args {
  return {
    active: { id: 1, rect: { current: { initial, translated: card } } },
    collisionRect: card,
    droppableRects: lanes,
    droppableContainers: containers,
    pointerCoordinates: pointer,
  } as unknown as Args;
}

describe("laneCollision", () => {
  it("puts a keyboard pickup that has not moved over the lane it came from", () => {
    expect(laneCollision(args(rect(20, 40, 190, 170))).map((c) => c.id)).toEqual(["screened"]);
  });

  it("names the lane the card overlaps most once it has moved", () => {
    expect(laneCollision(args(rect(260, 40, 190, 170))).map((c) => c.id)[0]).toBe("shortlisted");
  });

  it("uses the pointer when there is one", () => {
    const result = laneCollision(args(rect(20, 40, 190, 170), rect(20, 40, 190, 170), { x: 300, y: 100 }));
    expect(result.map((c) => c.id)).toEqual(["shortlisted"]);
  });
});
