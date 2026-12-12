import { describe, expect, it } from "vitest";
import { draftText, mailtoLink } from "./email";

describe("email drafts", () => {
  it("builds the text to copy with the subject first", () => {
    expect(draftText("Delay?", "Hello,\nthanks.")).toBe("Subject: Delay?\n\nHello,\nthanks.");
  });

  it("builds a mailto link that keeps special characters and line breaks", () => {
    const link = mailtoLink("Lead time & price?", "Dear team,\nCan you ship 500 units?");
    expect(link.startsWith("mailto:?subject=")).toBe(true);
    const params = new URLSearchParams(link.slice("mailto:?".length));
    expect(params.get("subject")).toBe("Lead time & price?");
    expect(params.get("body")).toBe("Dear team,\r\nCan you ship 500 units?");
  });
});
