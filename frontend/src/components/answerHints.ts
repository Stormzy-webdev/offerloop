// A short example for each seeded question, shown as the grey hint in an empty box.
// They're invented, only there to show the shape of a good answer. Questions you add
// yourself get the general hint.
const HINTS: Record<string, string> = {
  "Notice period": "e.g. One month's notice",
  "Salary expectation": "e.g. R35 000 a month, open to discussion",
  "Location and transport": "e.g. Based in Cape Town, I have my own car",
  "Why this role?": "e.g. The work matches what I enjoy building, and the team ships often",
  "Why are you moving into software?": "e.g. I enjoy building things people use, and I've been doing it for a while",
  "Your strongest project": "e.g. The project, what it does, and what you built yourself",
};

export const DEFAULT_HINT = "Fill this in once and copy it from any screen.";

export function answerHint(question: string): string {
  return HINTS[question] ?? DEFAULT_HINT;
}
