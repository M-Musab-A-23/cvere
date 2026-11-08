import { describe, expect, it } from "vitest";
import { buildAccessMailto, DEFAULT_ACCESS_EMAIL } from "./accessRequest";
import { isValidEmail, validateAccessRequest, validateSignIn } from "./validation";

describe("email check", () => {
  it("accepts ordinary addresses and rejects the rest", () => {
    expect(isValidEmail("sara.khan@company.com")).toBe(true);
    expect(isValidEmail("  sara@company.co.uk ")).toBe(true);
    for (const bad of ["", "sara", "sara@", "@company.com", "sara@company", "sa ra@company.com"]) {
      expect(isValidEmail(bad), bad).toBe(false);
    }
  });
});

describe("validateSignIn", () => {
  it("asks for both fields", () => {
    expect(validateSignIn({ email: "", password: "" })).toEqual({
      email: "Enter your work email.",
      password: "Enter your password.",
    });
  });

  it("flags a malformed email but never judges the password length or content", () => {
    expect(validateSignIn({ email: "nope", password: "x" })).toEqual({ email: "Enter a valid email address." });
    expect(validateSignIn({ email: "a@b.co", password: "x" })).toEqual({});
  });

  it("stops oversized input before it is sent", () => {
    const long = `${"a".repeat(320)}@b.co`;
    expect(validateSignIn({ email: long, password: "x" }).email).toBe("That email address is too long.");
    expect(validateSignIn({ email: "a@b.co", password: "p".repeat(1001) }).password).toBe("That password is too long.");
  });
});

describe("validateAccessRequest", () => {
  it("needs a name and an email", () => {
    expect(validateAccessRequest({ name: "  ", email: "" })).toEqual({
      name: "Enter your full name.",
      email: "Enter your work email.",
    });
  });

  it("passes a good request and limits the name to the server's 200 characters", () => {
    expect(validateAccessRequest({ name: "Sara Khan", email: "sara@company.com" })).toEqual({});
    expect(validateAccessRequest({ name: "n".repeat(201), email: "sara@company.com" }).name).toBe(
      "That name is too long."
    );
  });
});

describe("buildAccessMailto", () => {
  it("addresses the admin and encodes the subject and the body", () => {
    const href = buildAccessMailto({ name: " Sara Khan ", email: "sara@company.com " });
    expect(href.startsWith(`mailto:${DEFAULT_ACCESS_EMAIL}?subject=CVere%20access%20request&body=`)).toBe(true);
    const body = decodeURIComponent(href.split("&body=")[1]);
    expect(body).toContain("Name: Sara Khan");
    expect(body).toContain("Email: sara@company.com");
    expect(body.split("\r\n")).toHaveLength(4);
  });

  it("keeps awkward characters from breaking the link", () => {
    const href = buildAccessMailto({ name: "Zoe & Co? #1", email: "z@c.co" }, "admin@x.test");
    expect(href.startsWith("mailto:admin@x.test?")).toBe(true);
    expect(href.split("&body=")[1]).not.toMatch(/[ &#?]/);
    expect(decodeURIComponent(href.split("&body=")[1])).toContain("Name: Zoe & Co? #1");
  });
});
