/** What the planner copies: the subject line, a blank line, then the message. */
export function draftText(subject: string, body: string): string {
  return `Subject: ${subject}\n\n${body}`;
}

/** A mailto link that fills in the subject and the message. The recipient stays empty: the data has no email addresses. */
export function mailtoLink(subject: string, body: string): string {
  const crlf = (text: string) => text.replace(/\r?\n/g, "\r\n"); // mail clients expect CRLF line breaks
  return `mailto:?subject=${encodeURIComponent(subject)}&body=${encodeURIComponent(crlf(body))}`;
}

/** Copies text to the clipboard. Falls back to a hidden text box where the clipboard API is not available (plain http). */
export async function copyText(text: string): Promise<boolean> {
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fall through to the old way
  }
  const box = document.createElement("textarea");
  box.value = text;
  box.style.position = "fixed";
  box.style.opacity = "0";
  document.body.appendChild(box);
  box.select();
  try {
    return document.execCommand("copy");
  } catch {
    return false;
  } finally {
    box.remove();
  }
}
