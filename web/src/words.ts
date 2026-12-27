/* Plain words for the hub's own terms. */
export const SKILLS: Record<string, string> = {
  "log-triage": "Lead: builds the timeline",
  "root-cause": "Finds the cause",
  "fix-verification": "Tries to disprove it",
};

export const MODES: Record<string, string> = {
  live: "LIVE AI",
  replay: "REPLAY of recorded AI",
  scripted: "SCRIPTED, not AI",
};

export const OUTCOMES: Record<string, string> = {
  passed: "Passed",
  wrong_work: "Wrong work",
  invented_evidence: "Invented evidence",
  bad_format: "Unusable answer",
  not_delivered: "Not delivered",
};

export const ACTIONS: Record<string, string> = {
  register: "Joined the network",
  session_open: "Signed in",
  offer: "Offered a job",
  hire: "Hired for a job",
  accept: "Accepted a job",
  decline: "Turned a job down",
  submit: "Handed in work",
  check: "Work was checked",
  retry: "Given one more try",
  revision: "Verifier objected",
  job_removed: "Job taken away",
  choose_top_ranked: "Hired the top-ranked agent",
  choose_not_top_ranked: "Hired a close second",
  review: "Left a review",
  report: "Wrote the final report",
  approved: "A person approved",
  rejected: "A person rejected",
  alert: "Alert for a person",
  identity_violation: "Caught impersonating",
  agent_state: "Agent state changed",
  pause: "Paused",
  resume: "Resumed",
  revoke: "Key revoked",
  release: "Released from quarantine",
  stop_all: "Everything stopped",
  resume_all: "Everything resumed",
  set_mode: "Run mode set",
  refused_request: "Request refused",
  refused_message: "Message refused",
  refused_action: "Action refused",
  ai_limit: "AI limit: more time given",
  run_attack: "Attack started",
  continue_task: "A person asked to carry on",
  test_owner_created: "Test owner created",
  replace_key: "Key replaced",
  allow_owner: "Owner allowed another agent",
};

export const settingWords = (changes: Record<string, string | number>) =>
  Object.entries(changes).map(([name, value]) => `${name} = ${value}`).join(", ");
