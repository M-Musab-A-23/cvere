import { describe, expect, it } from "vitest";
import { claimVerdict, groupClaims } from "./verdictGroups";
import type { VerifiedClaim } from "./types";

const claim = (id: string, verdict: VerifiedClaim["verdict"], results: Array<{ verdict: string }> = [{ verdict: "supported" }]) =>
  ({ claim_id: id, kind: "skill", section: "skills", text: id, verdict, results }) as unknown as VerifiedClaim;

describe("claimVerdict", () => {
  it("uses the claim's verdict, then the first check's, then unchecked", () => {
    expect(claimVerdict(claim("a", "contradicted"))).toBe("contradicted");
    expect(claimVerdict(claim("b", null, [{ verdict: "partly_supported" }]))).toBe("partly_supported");
    expect(claimVerdict(claim("c", null, []))).toBe("unchecked");
  });
});

describe("groupClaims", () => {
  it("groups by verdict with contradicted first and unverifiable last", () => {
    const groups = groupClaims([
      claim("u", "unverifiable"),
      claim("s", "supported"),
      claim("c", "contradicted"),
      claim("p", "partly_supported"),
      claim("s2", "supported"),
    ]);
    expect(groups.map((g) => [g.verdict, g.claims.map((c) => c.claim_id)])).toEqual([
      ["contradicted", ["c"]],
      ["supported", ["s", "s2"]],
      ["partly_supported", ["p"]],
      ["unverifiable", ["u"]],
    ]);
  });

  it("leaves out claims nobody checked and groups with no claim", () => {
    const groups = groupClaims([claim("n", "supported", []), claim("s", "supported")]);
    expect(groups).toHaveLength(1);
    expect(groups[0].claims.map((c) => c.claim_id)).toEqual(["s"]);
  });

  it("is empty when nothing was checked", () => {
    expect(groupClaims([])).toEqual([]);
  });
});
