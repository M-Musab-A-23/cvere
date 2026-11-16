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
    const say = makeAnnouncements(CARDS, COLUMNS, MOVES);
    expect(say.onDragOver!({ ...active(shortlisted), ...over("screened") } as never)).toBe("Over Screened, allowed");
  });

  it("says a lane is not allowed and names where the card is from", () => {
    const say = makeAnnouncements(CARDS, COLUMNS, MOVES);
    expect(say.onDragOver!({ ...active(shortlisted), ...over("rejected") } as never)).toBe("Over Rejected, not allowed from Shortlisted");
    expect(say.onDragOver!({ ...active(shortlisted), ...over("interview") } as never)).toBe("Over Interview, not allowed from Shortlisted");
  });

  it("says when the card is back over the lane it started in, or over no lane, once it has moved", () => {
    const sayNow = makeAnnouncements(CARDS, COLUMNS, MOVES);
    sayNow.onDragOver!({ ...active(shortlisted), ...over("screened") } as never);
    expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("shortlisted") } as never)).toBe("Over Shortlisted, where CV-000003 started");
    expect(sayNow.onDragOver!({ ...active(shortlisted), ...over(null) } as never)).toBe("CV-000003 is not over a lane");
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

  describe("at pickup", () => {
    it("does not announce the source lane before the card has moved, so the pick up stays", () => {
      const sayNow = makeAnnouncements(CARDS, COLUMNS, MOVES);
      expect(sayNow.onDragStart!(active(shortlisted) as never)).toBe("Picked up CV-000003 from Shortlisted");
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("shortlisted") } as never)).toBeUndefined();
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over(null) } as never)).toBeUndefined();
    });

    it("does not announce an over change that comes in the same tick as the pickup", () => {
      const sayNow = makeAnnouncements(CARDS, COLUMNS, MOVES);
      sayNow.onDragStart!(active(shortlisted) as never);
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("screened") } as never)).toBeUndefined();
    });

    it("announces the first lane the person moves to, once the tick has passed", async () => {
      const sayNow = makeAnnouncements(CARDS, COLUMNS, MOVES);
      sayNow.onDragStart!(active(shortlisted) as never);
      await new Promise((resolve) => setTimeout(resolve, 5));
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("screened") } as never)).toBe("Over Screened, allowed");
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("rejected") } as never)).toBe("Over Rejected, not allowed from Shortlisted");
    });

    it("starts again for the next pickup", async () => {
      const sayNow = makeAnnouncements(CARDS, COLUMNS, MOVES);
      sayNow.onDragStart!(active(shortlisted) as never);
      await new Promise((resolve) => setTimeout(resolve, 5));
      sayNow.onDragOver!({ ...active(shortlisted), ...over("screened") } as never);
      sayNow.onDragStart!(active(shortlisted) as never);
      expect(sayNow.onDragOver!({ ...active(shortlisted), ...over("shortlisted") } as never)).toBeUndefined();
    });
  });
});
