import { describe, expect, it } from "vitest";
import { instructions, makeAnnouncements } from "./announcements";
import { CARDS, COLUMNS, MOVES } from "./testData";

const say = makeAnnouncements(CARDS, COLUMNS, MOVES);
const active = (id: number) => ({ active: { id } as never });
const over = (id: string | null) => ({ over: id ? ({ id } as never) : null });
// CV-000003 is in Shortlisted; CV-000002 is in Screened.
const shortlisted = 3;

describe("announcements", () => {
  it("says what was picked up and the lane it came from", () => {
    expect(say.onDragStart!(active(shortlisted) as never)).toBe("Picked up CV-000003 from Shortlisted");
    expect(say.onDragStart!(active(5) as never)).toBe("Picked up CV-000005 from Applied");
  });

  it("says a lane is allowed", () => {
    expect(say.onDragOver!({ ...active(shortlisted), ...over("screened") } as never)).toBe("Over Screened, allowed");
  });

  it("says a lane is not allowed and names where the card is from", () => {
    expect(say.onDragOver!({ ...active(shortlisted), ...over("rejected") } as never)).toBe("Over Rejected, not allowed from Shortlisted");
    expect(say.onDragOver!({ ...active(shortlisted), ...over("interview") } as never)).toBe("Over Interview, not allowed from Shortlisted");
  });

  it("says when the card is over the lane it started in, or over no lane", () => {
    expect(say.onDragOver!({ ...active(shortlisted), ...over("shortlisted") } as never)).toBe("Over Shortlisted, where CV-000003 started");
    expect(say.onDragOver!({ ...active(shortlisted), ...over(null) } as never)).toBe("CV-000003 is not over a lane");
  });

  it("says where the card moved from and to", () => {
    expect(say.onDragEnd!({ ...active(shortlisted), ...over("screened") } as never)).toBe("Moved CV-000003 from Shortlisted to Screened");
  });

  it("says the card stays when it is dropped where it cannot go, where it started, or outside", () => {
    expect(say.onDragEnd!({ ...active(shortlisted), ...over("rejected") } as never)).toBe(
      "CV-000003 cannot move to Rejected from Shortlisted, it stays in Shortlisted"
    );
    expect(say.onDragEnd!({ ...active(shortlisted), ...over("shortlisted") } as never)).toBe("CV-000003 stays in Shortlisted");
    expect(say.onDragEnd!({ ...active(shortlisted), ...over(null) } as never)).toBe(
      "CV-000003 was dropped outside the lanes, it stays in Shortlisted"
    );
  });

  it("says the move was cancelled and where the card stays", () => {
    expect(say.onDragCancel!({ ...active(shortlisted), ...over(null) } as never)).toBe("Move cancelled, CV-000003 stays in Shortlisted");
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
