/* Plain words for the hub's own terms. */
export const SKILLS: Record<string, string> = {
  "log-triage": "Lead: builds the timeline",
  "root-cause": "Finds the cause",
  "fix-verification": "Tries to disprove it",
};

export const MODES: Record<string, string> = {
  live: "LIVE AI",
  replay: "Demo: recorded AI answers",
  scripted: "SCRIPTED, not AI",
};

export const OUTCOMES: Record<string, string> = {
  passed: "Passed",
  wrong_work: "Wrong work",
  invented_evidence: "Invented evidence",
  bad_format: "Unusable answer",
  not_delivered: "Not delivered",
};

export const settingWords = (changes: Record<string, string | number>) =>
  Object.entries(changes).map(([name, value]) => `${name} = ${value}`).join(", ");

/* Scores always show one decimal place. */
export const one = (value: number) => value.toFixed(1);
export const signed = (value: number) => `${value > 0 ? "+" : ""}${value.toFixed(1)}`;
