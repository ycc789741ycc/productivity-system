import { describe, expect, it } from "vitest";

import { allowedTransitions, isTerminal } from "./types";

describe("allowedTransitions", () => {
  it("Open can move to Doing or Failed", () => {
    expect(allowedTransitions("Open")).toEqual(["Doing", "Failed"]);
  });

  it("Doing can move to Open, Done or Failed", () => {
    expect(allowedTransitions("Doing").sort()).toEqual(["Done", "Failed", "Open"].sort());
  });

  it("Done can only reopen", () => {
    expect(allowedTransitions("Done")).toEqual(["Open"]);
  });

  it("Failed can only reopen", () => {
    expect(allowedTransitions("Failed")).toEqual(["Open"]);
  });
});

describe("isTerminal", () => {
  it.each(["Done", "Failed"] as const)("%s is terminal", (s) => {
    expect(isTerminal(s)).toBe(true);
  });

  it.each(["Open", "Doing"] as const)("%s is not terminal", (s) => {
    expect(isTerminal(s)).toBe(false);
  });
});
