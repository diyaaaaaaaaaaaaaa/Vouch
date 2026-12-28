/* What the hub sends. Only the fields the pages read. */
export type Status = { view?: boolean; mode: string; stop_all: boolean; demo: boolean; online: string[] };

export type Review = { job_id: string; reviewer_id: string; reviewee_id: string; value: number; reason: string};

export type SkillRecord = {
  score: number; confidence: number; on_probation: boolean; passed: number; failed: number;
};

export type Agent = {
  profile: { agent_id: string; name: string; description: string; skills: string[]; permissions: string[] };
  owner_name: string;
  status: string;
  overall_score: number;
  skills: Record<string, SkillRecord>;
  reviews_received: Review[];
  paused_by: string | null;
  vouchers?: { agent_id: string; name: string; skill: string; state: string }[];
};

export type TaskRow = { task_id: string; state: string; probation: boolean; mode: string | null };

export type Citation = { line_id: string; quote: string };

export type Output = {
  timeline?: Citation[]; cause_setting?: string; evidence?: Citation[];
  verdict?: string; fix?: Record<string, string | number>;
};

export type Step = {
  step_id: string; skill: string; agent_id: string; state: string; attempt: number;
  check_outcome: string | null; check_reason: string | null;
  signed_output: { body: { output: Output } } | null;
};

export type Candidate = { agent_id: string; name: string; score: number; may_choose: boolean };

export type Choice = {
  skill: string; chosen_id: string; reason: string; top_choice: boolean; candidates: Candidate[];
};

export type Task = {
  task_id: string; state: string; lead_id: string | null; mode: string | null;
  note: string | null; reused: string | null;
  report: { text: string } | null;
  steps: Step[];
  choices: Choice[];
  reviews: Review[];
  review_points?: Record<string, number>; // by job: how far its review moved the skill
};

export type Entry = {
  index: number; time_ms: number; actor: string; action: string; reason: string;
  details: Record<string, any>;
  text: string; // the hub's sentence: what happened and why
};

export type LogLine = { id: string; time: string; level: string; message: string };

export type Story = {
  title: string; report: string; logs: LogLine[];
  error_before: number; restoring: Record<string, number>;
  fix: Record<string, string | number> | null; error_after: number | null;
  events: Entry[];
};

export type Change = {
  index: number; time_ms: number; reason: string; kind: string; skill?: string; case_id?: string;
  outcome?: string; counted?: boolean; before?: number; after?: number; value?: number; reviewer_id?: string;
};

export type Alert = { seq: number; agent_id: string | null; text: string; at_ms: number; count: number };

export type Standing = {
  overall: number; status: string; skills: Record<string, number>; backed_by?: string[];
};

export type AttackReport = {
  attack: string; level: string; label: string; tried: string; result: string;
  summary?: string; reason: string;
  finished_ms: number;
  steps: { what: string; response: string; log: { entry: number; text: string }[] }[];
  attempts: { what: string; result: string; why: string }[];
  attackers: Record<string, { before: Standing; after: Standing }>;
  honest: Record<string, { before: Standing; after: Standing }>;
  outcome?: string; // the dishonest AI demo has an outcome, not attack attempts
  dishonest?: Dishonest;
};

export type Dishonest = {
  label: string; note: string; task_state: string;
  first: { cause_setting: string; evidence: Citation[] } | null;
  changed_to: string | null;
  verdicts: { agent: string; verdict: string; about: string; check: string | null; when: string }[];
  error_before: number; restoring: number | null;
  check: { outcome: string; reason: string } | null;
  replaced_by: string | null;
};

export type AttackState = {
  running: { attack: string; level: string } | null;
  error: string;
  results: Record<string, AttackReport>;
  recorded?: Record<string, boolean>; // which dishonest AI attempts can be played
};
