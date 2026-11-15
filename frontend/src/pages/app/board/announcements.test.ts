import { describe, expect, it } from "vitest";
import { instructions, makeAnnouncements } from "./announcements";
import { CARDS, COLUMNS, MOVES } from "./testData";

const say = makeAnnouncements(CARDS, COLUMNS, MOVES);
const active = (id: number) => ({ active: { id } as never });
const over = (id: string | null) => ({ over: id ? ({ id } as never) : null });

describe("announcements", () => {
  it("says what was picked up, where from and where it can go", () => {
    expect(say.onDragStart!(active(1) as never)).toBe("Picked up CV-000001, from Screened. It can go to Shortlisted and Rejected.");
    expect(say.onDragStart!(active(3) as never)).toBe("Picked up CV-000003, from Shortlisted. It can go to Screened.");
  });

  it("says when a card has no lane to go to", () => {
    expect(say.onDragStart!(active(5) as never)).toBe("Picked up CV-000005, from Applied. It has no lane to go to.");
  });

  it("says which lane the card is over, and when that is where it started", () => {
    expect(say.onDragOver!({ ...active(1), ...over("shortlisted") } as never)).toBe("CV-000001 is over Shortlisted.");
    expect(say.onDragOver!({ ...active(1), ...over("screened") } as never)).toBe(
      "CV-000001 is over Screened, where it started. Dropping it here changes nothing."
    );
    expect(say.onDragOver!({ ...active(1), ...over(null) } as never)).toBe("CV-000001 is not over a lane.");
  });

  it("says where the card was dropped", () => {
    expect(say.onDragEnd!({ ...active(1), ...over("rejected") } as never)).toBe("CV-000001 was dropped in Rejected.");
    expect(say.onDragEnd!({ ...active(1), ...over("screened") } as never)).toBe("CV-000001 was dropped in Screened. Nothing changed.");
    expect(say.onDragEnd!({ ...active(1), ...over(null) } as never)).toBe("CV-000001 was dropped outside the lanes. It stays in Screened.");
  });

  it("says the move was cancelled and where the card stays", () => {
    expect(say.onDragCancel!({ ...active(4), ...over(null) } as never)).toBe("Move cancelled. CV-000004 stays in Rejected.");
  });

  it("says nothing for a card it does not know", () => {
    expect(say.onDragStart!(active(99) as never)).toBeUndefined();
    expect(say.onDragEnd!({ ...active(99), ...over("rejected") } as never)).toBeUndefined();
  });

  it("explains the keyboard in the instructions", () => {
    expect(instructions.draggable).toMatch(/Space or Enter/);
    expect(instructions.draggable).toMatch(/arrow keys/);
    expect(instructions.draggable).toMatch(/Escape/);
    expect(instructions.draggable).toMatch(/Move to menu/);
  });
});
