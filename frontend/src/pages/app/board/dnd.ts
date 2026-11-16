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
 *  most. A card picked up with the keyboard has not moved yet, so it is over the lane it came from:
 *  the overlap alone could name the neighbouring lane and announce a move nobody made. */
export const laneCollision: CollisionDetection = (args) => {
  const hit = pointerWithin(args);
  if (hit.length > 0) return hit;
  const home = sourceLane(args);
  return home ? [home] : rectIntersection(args);
};

/** The lane a keyboard drag started in, while the card has not moved from its place; otherwise null. */
function sourceLane({ active, collisionRect, droppableRects, droppableContainers, pointerCoordinates }: Parameters<CollisionDetection>[0]) {
  const initial = active?.rect.current.initial;
  if (pointerCoordinates || !initial || !collisionRect) return null;
  if (Math.abs(collisionRect.left - initial.left) > 1 || Math.abs(collisionRect.top - initial.top) > 1) return null;
  const x = initial.left + initial.width / 2;
  const y = initial.top + initial.height / 2;
  for (const container of droppableContainers) {
    const rect = droppableRects.get(container.id);
    if (rect && x >= rect.left && x <= rect.left + rect.width && y >= rect.top && y <= rect.top + rect.height) {
      return { id: container.id, data: { droppableContainer: container, value: 0 } };
    }
  }
  return null;
}

/** Marks a key this module presses again, so it is not held a second time. */
const PRESSED_AGAIN = Symbol("pressed again");

/** The keyboard sensor listens for keys on the document, so a key pressed again goes there. */
function pressAgain(code: string, key: string) {
  const event = new KeyboardEvent("keydown", { code, key, bubbles: true, cancelable: true });
  Object.defineProperty(event, PRESSED_AGAIN, { value: true });
  document.dispatchEvent(event);
}

const ARROWS = ["ArrowLeft", "ArrowRight"];

/** The keyboard sensor starts listening for keys a moment after the pickup, so an arrow pressed at
 *  once would reach nobody. From the pickup until the sensor listens, this holds the arrow keys and
 *  then presses them again, in order. Returns a function that stops holding at once. */
export function holdEarlyArrows(): () => void {
  if (typeof window === "undefined") return () => undefined;
  const held: Array<{ code: string; key: string }> = [];
  let done = false;
  const hold = (event: KeyboardEvent) => {
    if (PRESSED_AGAIN in event || !ARROWS.includes(event.code)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    held.push({ code: event.code, key: event.key });
  };
  const release = () => {
    if (done) return;
    done = true;
    window.removeEventListener("keydown", hold, true);
    held.forEach(({ code, key }) => pressAgain(code, key));
  };
  window.addEventListener("keydown", hold, true);
  // The sensor attaches its listener in a timeout after the pickup; two frames and a timeout later
  // it is listening and the lanes have been measured.
  window.requestAnimationFrame(() => window.requestAnimationFrame(() => window.setTimeout(release, 0)));
  return () => {
    done = true;
    window.removeEventListener("keydown", hold, true);
  };
}

/** How many frames a key pressed before the lanes are measured waits for them, at most. */
export const MAX_WAIT_FRAMES = 60;
let waiting: { frame: number; tries: number } | null = null;

/** A key pressed right after the pickup, before the library has measured the lanes, would be lost.
 *  It is pressed again on the next frame instead, until the lanes are measured or a second has
 *  passed, so a fast keypress still moves the card. */
export function replayWhenMeasured(code: string, key: string) {
  if (typeof window === "undefined") return;
  const tries = (waiting?.tries ?? 0) + 1;
  if (tries > MAX_WAIT_FRAMES) {
    waiting = null;
    return;
  }
  if (waiting) window.cancelAnimationFrame(waiting.frame);
  const frame = window.requestAnimationFrame(() => {
    if (waiting) waiting = { ...waiting, frame: -1 };
    pressAgain(code, key);
  });
  waiting = { frame, tries };
}

/** Left and Right Arrow move a picked-up card to the next lane, whether or not it accepts the card:
 *  a lane it cannot go to is announced as such. Up and Down do nothing: the lanes are side by side. */
export const laneCoordinates: KeyboardCoordinateGetter = (event, { currentCoordinates, context }) => {
  const forward = event.code === "ArrowRight";
  if (!forward && event.code !== "ArrowLeft") return undefined;
  event.preventDefault();
  const { collisionRect, droppableRects, droppableContainers } = context;
  const lanes = droppableContainers
    .getEnabled()
    .map((container) => ({ rect: droppableRects.get(container.id) }))
    .flatMap(({ rect }) => (rect ? [rect] : []))
    .sort((a, b) => a.left - b.left);
  if (!collisionRect || lanes.length === 0) {
    replayWhenMeasured(event.code, event.key);
    return undefined;
  }
  waiting = null;
  const middle = collisionRect.left + collisionRect.width / 2;
  // The lane the card is in (the last one that starts at or before its middle), then the one beside it
  // in the direction of the key. The first key press from a pickup so goes to the neighbour, never
  // skips one.
  const here = lanes.reduce((found, rect, index) => (rect.left <= middle ? index : found), 0);
  const next = lanes[here + (forward ? 1 : -1)];
  if (!next) return undefined;
  return { x: next.left + 8, y: currentCoordinates.y };
};
