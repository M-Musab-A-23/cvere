// Which side of the lanes still has lanes out of sight.

export type Edges = { left: boolean; right: boolean };

/** More to the left once the lanes were scrolled; more to the right until the end is reached. One
 *  pixel of slack, because scroll positions are fractions on a zoomed or scaled screen. */
export function scrollEdges(scrollLeft: number, clientWidth: number, scrollWidth: number): Edges {
  return { left: scrollLeft > 1, right: scrollLeft + clientWidth < scrollWidth - 1 };
}
