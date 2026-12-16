import { useEffect, useRef } from "react";

/**
 * Calls `onPaste` when the user presses Ctrl+V anywhere on the page that is
 * not a text field. Pasting into an input or textarea keeps working as normal.
 *
 * Very short pastes are ignored: a job advert is never a few words, and this
 * stops a stray Ctrl+V (a URL, a name) from creating a job by accident.
 */
export const MIN_ADVERT_LENGTH = 80;

function isTextField(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  return target.isContentEditable || target.closest("input, textarea, select, [contenteditable]") !== null;
}

export function usePasteAnywhere(onPaste: (text: string) => void, onTooShort?: () => void): void {
  // Keep the latest callbacks in a ref, so the listener is added only once.
  const handlers = useRef({ onPaste, onTooShort });
  handlers.current = { onPaste, onTooShort };

  useEffect(() => {
    function handle(event: ClipboardEvent) {
      if (isTextField(event.target)) return;
      const text = event.clipboardData?.getData("text/plain")?.trim() ?? "";
      if (!text) return;
      event.preventDefault();
      if (text.length < MIN_ADVERT_LENGTH) {
        handlers.current.onTooShort?.();
        return;
      }
      handlers.current.onPaste(text);
    }
    document.addEventListener("paste", handle);
    return () => document.removeEventListener("paste", handle);
  }, []);
}
