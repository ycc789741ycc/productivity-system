import { describe, expect, it } from "vitest";

import { getPlainText } from "./plainText";

describe("getPlainText", () => {
  it("leaves plain text alone", () => {
    expect(getPlainText("It fails maybe once a day.")).toBe("It fails maybe once a day.");
  });

  it("strips Markdown syntax and joins blocks with spaces", () => {
    expect(getPlainText("# Title\n\nSome **bold** and `code`.\n\n- one\n- two")).toBe(
      "Title Some bold and code. one two",
    );
  });

  it("keeps link text, image alt text and table cells", () => {
    expect(
      getPlainText("[docs](https://x.y) ![chart](c.png)\n\n| a | b |\n|---|---|\n| 1 | 2 |"),
    ).toBe("docs chart a b 1 2");
  });

  it("returns an empty string for empty input", () => {
    expect(getPlainText("")).toBe("");
  });
});
