import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ScrollArea, edgesOf } from "./ScrollArea";

describe("edgesOf", () => {
  it("fades no edge when everything fits", () => {
    expect(edgesOf({ scrollLeft: 0, scrollWidth: 400, clientWidth: 400 })).toEqual({ start: false, end: false });
  });

  it("fades the end at the start, both in the middle and the start at the end", () => {
    expect(edgesOf({ scrollLeft: 0, scrollWidth: 800, clientWidth: 400 })).toEqual({ start: false, end: true });
    expect(edgesOf({ scrollLeft: 200, scrollWidth: 800, clientWidth: 400 })).toEqual({ start: true, end: true });
    expect(edgesOf({ scrollLeft: 400, scrollWidth: 800, clientWidth: 400 })).toEqual({ start: true, end: false });
  });
});

describe("ScrollArea", () => {
  it("is a named region a keyboard can reach", () => {
    render(
      <ScrollArea label="Users, scrolls sideways">
        <table>
          <tbody>
            <tr>
              <td>Row</td>
            </tr>
          </tbody>
        </table>
      </ScrollArea>
    );
    const region = screen.getByRole("region", { name: "Users, scrolls sideways" });
    expect(region).toHaveAttribute("tabindex", "0");
    expect(region.className).toMatch(/overflow-x-auto/);
    expect(region.className).toMatch(/focus-ring/);
  });
});
