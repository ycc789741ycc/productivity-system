import { describe, expect, it } from "vitest";

import { parseTicketSort } from "./boardSort";

describe("parseTicketSort", () => {
  it("accepts the two known orders", () => {
    expect(parseTicketSort("due")).toBe("due");
    expect(parseTicketSort("newest")).toBe("newest");
  });

  it("ignores anything else", () => {
    expect(parseTicketSort("title")).toBeNull();
    expect(parseTicketSort(null)).toBeNull();
    expect(parseTicketSort(undefined)).toBeNull();
  });
});
