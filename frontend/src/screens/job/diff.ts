/**
 * A word-level diff, to show a suggested CV line as tracked changes:
 * words Claude removed are struck through, words it added are highlighted.
 *
 * It uses the classic "longest common subsequence" table. CV lines are short
 * (under 60 words), so the n x m table is tiny and this runs instantly.
 */

export interface DiffPart {
  kind: "same" | "del" | "ins";
  text: string;
}

/** Split into words, keeping the spaces as their own tokens so the text rebuilds exactly. */
function tokens(text: string): string[] {
  return text.split(/(\s+)/).filter((token) => token !== "");
}

export function wordDiff(before: string, after: string): DiffPart[] {
  const a = tokens(before);
  const b = tokens(after);

  // lcs[i][j] = length of the longest common subsequence of a[i..] and b[j..].
  const lcs: number[][] = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      lcs[i]![j] = a[i] === b[j] ? lcs[i + 1]![j + 1]! + 1 : Math.max(lcs[i + 1]![j]!, lcs[i]![j + 1]!);
    }
  }

  // Walk the table from the start, emitting same / deleted / inserted tokens.
  const parts: DiffPart[] = [];
  const push = (kind: DiffPart["kind"], text: string) => {
    const last = parts[parts.length - 1];
    if (last && last.kind === kind) last.text += text;
    else parts.push({ kind, text });
  };
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      push("same", a[i]!);
      i++;
      j++;
    } else if (lcs[i + 1]![j]! >= lcs[i]![j + 1]!) {
      push("del", a[i++]!);
    } else {
      push("ins", b[j++]!);
    }
  }
  while (i < a.length) push("del", a[i++]!);
  while (j < b.length) push("ins", b[j++]!);
  return parts;
}

/** Words in a piece of text (spaces don't count). */
const wordCount = (text: string) => text.split(/\s+/).filter(Boolean).length;

/**
 * How much of a line was rewritten, from 0 (same) to 1 (nothing in common):
 * removed words plus added words, as a share of the words in both versions.
 * A heavy rewrite is hard to read as tracked changes, so the page shows it clean.
 */
export function changeRatio(before: string, after: string): number {
  const total = wordCount(before) + wordCount(after);
  if (total === 0) return 0;
  const changed = wordDiff(before, after)
    .filter((part) => part.kind !== "same")
    .reduce((sum, part) => sum + wordCount(part.text), 0);
  return changed / total;
}

/** Above this share of changed words, show the new text clean with the original underneath. */
export const BIG_REWRITE = 0.4;
