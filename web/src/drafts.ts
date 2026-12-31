/** Unsent answers, kept in this browser so that a reload or a crash does not lose them. */

const PREFIX = "draft:";

export function readDraft(questionId: number): string {
  try {
    return localStorage.getItem(PREFIX + questionId) ?? "";
  } catch {
    return ""; // Storage can be blocked. Drafts then last until the page closes.
  }
}

export function saveDraft(questionId: number, text: string): void {
  try {
    if (text) localStorage.setItem(PREFIX + questionId, text);
    else localStorage.removeItem(PREFIX + questionId);
  } catch {
    // Same as above.
  }
}

/** Answers are private, so do not leave them for the next person who uses this browser. */
export function clearDrafts(): void {
  try {
    for (const key of Object.keys(localStorage)) if (key.startsWith(PREFIX)) localStorage.removeItem(key);
  } catch {
    // Same as above.
  }
}
