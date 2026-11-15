// The drag and drop setup of the board: which devices start a drag, how the lane under the card is
// found, and how the arrow keys move a picked-up card from lane to lane.
import {
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  pointerWithin,
  rectIntersection,
  useSensor,
  useSensors,
  type CollisionDetection,
  type KeyboardCoordinateGetter,
} from "@dnd-kit/core";

/** Mouse after 6px of movement (so a click on the code still follows its link), touch after a
 *  short press (so a swipe still scrolls the lanes), and the keyboard with Space or Enter. */
export function useBoardSensors() {
  return useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 6 } }),
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor, { coordinateGetter: laneCoordinates })
  );
}

/** The lane under the pointer; when there is no pointer (the keyboard), the lane the card overlaps
 *  most. A lane that is disabled is not a drop target and is never returned. */
export const laneCollision: CollisionDetection = (args) => {
  const hit = pointerWithin(args);
  return hit.length > 0 ? hit : rectIntersection(args);
};

/** Left and Right Arrow move a picked-up card to the next lane that accepts it, skipping lanes that
 *  are disabled for this card. Up and Down do nothing: the lanes are side by side. */
export const laneCoordinates: KeyboardCoordinateGetter = (event, { currentCoordinates, context }) => {
  const forward = event.code === "ArrowRight";
  if (!forward && event.code !== "ArrowLeft") return undefined;
  event.preventDefault();
  const { collisionRect, droppableRects, droppableContainers } = context;
  if (!collisionRect) return undefined;
  const middle = collisionRect.left + collisionRect.width / 2;
  const lanes = droppableContainers
    .getEnabled()
    .map((container) => ({ rect: droppableRects.get(container.id) }))
    .flatMap(({ rect }) => (rect ? [rect] : []))
    .sort((a, b) => a.left - b.left);
  const next = forward ? lanes.find((rect) => rect.left > middle) : [...lanes].reverse().find((rect) => rect.left + rect.width < middle);
  if (!next) return undefined;
  return { x: next.left + 8, y: currentCoordinates.y };
};
