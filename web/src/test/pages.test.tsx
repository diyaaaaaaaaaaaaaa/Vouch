import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { App } from "../App";
import { enterAsOperator, forgetOperator } from "../api";

const PAGES = ["", "network", "task", "attacks", "log"];
const LONG = "very-long-word".repeat(300);
const HTML = '<img src=x onerror="window.hacked=true"><b>bold</b>';

/* A stand-in hub: each path answers with what the test gives, or an empty list. */
function hub(extra: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    "/status": { mode: "replay", stop_all: false, demo: true, online: [] },
    "/agents": { agents: [] },
    "/tasks": { tasks: [] },
    "/attacks": { running: null, error: "", results: {} },
    "/log?after=-1": { entries: [] },
    "/alerts": { alerts: [] },
    "/auth/demo-operator": { token: "test-token" },
    ...extra,
  };
  const calls: string[] = [];
  vi.stubGlobal("fetch", vi.fn(async (path: string, init?: RequestInit) => {
    calls.push(`${init?.method ?? "GET"} ${path}`);
    const answer = answers[path] ?? (path.startsWith("/log?") ? { entries: [] } : {});
    return new Response(JSON.stringify(answer), { status: 200 });
  }));
  return calls;
}

function open(page: string) {
  location.hash = page ? `#/${page}` : "";
  window.scrollTo = () => {};
  return render(<App />);
}

const agent = (name: string, status = "active", text = "") => ({
  profile: {
    agent_id: `did:key:${name}`, name, description: text, skills: ["root-cause"],
    permissions: ["submit_output"],
  },
  owner_name: "Test owner",
  status,
  overall_score: 57.1,
  skills: { "root-cause": { score: 57.1, confidence: 0.4, on_probation: false, passed: 3, failed: 0 } },
  reviews_received: text
    ? [{ job_id: "j1", reviewer_id: `did:key:${name}`, reviewee_id: "x", value: 50, reason: text }]
    : [],
  paused_by: status === "paused" ? "operator" : null,
});

afterEach(() => {
  cleanup();
  forgetOperator();
  vi.unstubAllGlobals();
});

describe("an empty hub", () => {
  const SAYS: Record<string, RegExp> = {
    "": /No agents connected yet/,
    network: /No agents yet/,
    task: /No task yet/,
    attacks: /Run it yourself to check/,
    log: /The log is empty/,
  };
  test.each(PAGES)("page '%s' says what to do next", async (page) => {
    hub();
    open(page);
    expect(await screen.findByText(SAYS[page])).toBeTruthy();
  });
});

describe("a stopped hub", () => {
  test.each(PAGES)("page '%s' says how to start it again", async (page) => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("no connection"); }));
    open(page);
    expect(await screen.findByText(/The hub is not answering/)).toBeTruthy();
    expect(screen.queryByText(/No agents yet/)).toBeNull();
  });
});

describe("text from agents", () => {
  test.each(PAGES)("page '%s' survives very long text", async (page) => {
    hub({
      "/agents": { agents: [agent(LONG, "active", LONG)] },
      "/log?after=-1": {
        entries: [{ index: 0, time_ms: 0, actor: "hub", action: "check", reason: LONG, details: {},
          text: LONG }],
      },
    });
    const view = open(page);
    await screen.findByText(/recorded AI answers/);
    expect(view.container.querySelector("main")!.textContent!.length).toBeGreaterThan(20);
  });

  test("HTML is shown as plain text, never run", async () => {
    hub({ "/agents": { agents: [agent("cause-finder", "active", HTML)] } });
    const view = open("network");
    expect(await screen.findByText(/<b>bold<\/b>/)).toBeTruthy();
    expect(view.container.querySelector("img")).toBeNull();
    expect(view.container.querySelector("b")).toBeNull();
  });
});

const entry = (index: number, action: string, more: object = {}) => ({
  index, time_ms: 0, actor: "did:key:cause-finder", action, reason: "no valid signature",
  details: {}, text: `Sentence for ${action}.`, ...more,
});

test("the log is a table that joins repeats and keeps the full sentence a click away", async () => {
  hub({
    "/agents": { agents: [agent("cause-finder")] },
    "/log?after=-1": { entries: [
      entry(0, "something_new"),
      entry(1, "check", { actor: "hub", details: {
        agent_id: "did:key:cause-finder", outcome: "passed", score_before: 57.1, score_after: 62.5,
      } }),
      entry(2, "refused_message"),
      entry(3, "refused_message", { details: { repeats: 3 } }),
      entry(4, "register", { actor: "did:key:some-owner", details: {
        agent_id: "did:key:cause-finder",
      } }),
    ] },
  });
  open("log");
  expect(await screen.findByText("Passed, 57.1 → 62.5")).toBeTruthy();
  expect(screen.getByText("×5")).toBeTruthy();
  expect(screen.getByText("An owner")).toBeTruthy();
  expect(screen.getByText("No valid signature")).toBeTruthy();
  expect(screen.getByText("Sentence for something_new.")).toBeTruthy();
  expect(screen.queryByText(/#1 Sentence for check/)).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Work checked" }));
  expect(screen.getByText("#1 Sentence for check.")).toBeTruthy();
  fireEvent.change(screen.getByRole("searchbox"), { target: { value: "for check" } });
  expect(screen.queryByText("Refused")).toBeNull();
});

test.each(["active", "probation", "paused", "quarantined", "revoked"])(
  "the status %s is written as a word", async (status) => {
    hub({ "/agents": { agents: [agent("cause-finder", status)] } });
    open("network");
    expect(await screen.findByText(status)).toBeTruthy();
  });

test("a first visitor has one button that enters and starts the first task", async () => {
  const lead = agent("triage-lead");
  const calls = hub({
    "/agents": { agents: [{ ...lead, skills: { "log-triage": lead.skills["root-cause"] } }] },
    "/tasks": { tasks: [] },
  });
  open("task");
  fireEvent.click(await screen.findByRole("button", { name: "Watch AI agents solve a problem" }));
  await vi.waitFor(() => expect(calls).toContain("POST /tasks"));
  expect(calls).toContain("POST /auth/demo-operator");
  expect(screen.queryByText("Take control")).toBeNull();
});

test("an attack shows its result, one sentence and the scores, with log entries closed", async () => {
  const standing = (overall: number) => ({ overall, status: "active", skills: {} });
  hub({
    "/attacks": { running: null, error: "", results: { "impersonation/basic": {
      result: "BLOCKED", summary: "It failed.", reason: "long", tried: "tried", finished_ms: 0,
      steps: [{ what: "one", response: "no", log: [{ entry: 1, text: "A sentence." }] }],
      attempts: [], honest: {},
      attackers: { attacker: { before: standing(57.1), after: standing(30) } },
    } } },
  });
  const view = open("attacks");
  expect(await screen.findByText("It failed.")).toBeTruthy();
  expect(screen.getByText("57.1 → 30.0")).toBeTruthy();
  expect(screen.getByText("Show log entries")).toBeTruthy();
  expect(view.container.querySelector("details")!.open).toBe(false);
});

const standing = (overall: number, status = "active") => ({ overall, status, skills: {} });
const finished = (result: string, extra = {}) => ({
  "/attacks": { running: null, error: "", results: { "impersonation/basic": {
    attack: "impersonation", level: "basic", result, summary: "It ended otherwise.", reason: "",
    tried: "tried", finished_ms: 0, steps: [], attempts: [], attackers: {}, honest: {}, ...extra,
  } } },
});

test("an expected result is told as a story, with roles and only changed rows", async () => {
  const same = { before: standing(57.1), after: standing(57.1) };
  hub(finished("BLOCKED", {
    attackers: { attacker: { before: standing(57.1), after: standing(10, "quarantined") } },
    honest: { "cause-finder": same, a: same, b: same, c: same, d: same, e: same },
  }));
  const view = open("attacks");
  expect(await screen.findByText("What Vouch did")).toBeTruthy();
  expect(screen.getByText("Attacker")).toBeTruthy();
  expect(screen.getByText(/cannot work until a person releases it/)).toBeTruthy();
  expect(screen.queryByText("cause-finder")).toBeNull();
  fireEvent.click(screen.getByRole("button", { name: "Show all agents" }));
  expect(screen.getByText("Victim")).toBeTruthy();
  expect(view.container.querySelector("details")!.open).toBe(false);
});

test("a run that ends differently shows the report's own summary", async () => {
  hub(finished("GOT THROUGH"));
  open("attacks");
  expect(await screen.findByText("It ended otherwise.")).toBeTruthy();
  expect(screen.queryByText("What Vouch did")).toBeNull();
});

test("a stopped network shows agents as stopped and keeps their status", async () => {
  hub({
    "/status": { mode: "replay", stop_all: true, demo: true, online: ["did:key:cause-finder"] },
    "/agents": { agents: [agent("cause-finder")] },
  });
  open("network");
  expect(await screen.findByText(/Stopped\./)).toBeTruthy();
  expect(screen.queryByText(/Running now/)).toBeNull();
  expect(screen.getByText("stopped")).toBeTruthy();
  expect(screen.queryByText("active")).toBeNull();
});

test("a paused agent says so and keeps its badge while everything is stopped", async () => {
  hub({
    "/status": { mode: "replay", stop_all: true, demo: true, online: ["did:key:cause-finder"] },
    "/agents": { agents: [agent("cause-finder", "paused")] },
  });
  open("network");
  expect(await screen.findByText(/Paused\./)).toBeTruthy();
  expect(screen.getByText("paused")).toBeTruthy();
  expect(screen.queryByText("stopped")).toBeNull();
});

test("a visitor is told how to get the controls", async () => {
  hub();
  open("attacks");
  expect(await screen.findByText(
    "Press Take control to run an attack. Refreshing the page signs you out.")).toBeTruthy();
});

test("a stopped network tells the operator how to continue", async () => {
  hub({ "/status": { mode: "replay", stop_all: true, demo: true, online: [] } });
  await enterAsOperator();
  open("task");
  expect(await screen.findByText("Everything is stopped. Press Resume all to continue.")).toBeTruthy();
  expect(screen.queryByText(/No lead is ready yet/)).toBeNull();
});

test("a score still loading says so, and then shows the fresh one", async () => {
  const before = agent("cause-finder");
  const after = { ...before, skills: { "root-cause": { ...before.skills["root-cause"], score: 62.5 } } };
  const task = taskIn("approval");
  const check = { index: 1, time_ms: 0, actor: "hub", action: "check", reason: "", text: "",
    details: { agent_id: "did:key:cause-finder", step_id: "s1", outcome: "passed", counted: true,
      job: ["s1", "did:key:cause-finder", "root-cause"], score_before: 57.1, score_after: 62.5 } };
  hub({ ...task, "/agents": { agents: [after] },
    "/tasks/t1/story": { ...task["/tasks/t1/story"], events: [check] } });
  open("task");
  expect(await screen.findByText("Updating…")).toBeTruthy();
  expect(await screen.findByText("62.5")).toBeTruthy();
  expect(screen.queryByText(/Later work/)).toBeNull();
});

test.each(["", "network"])("the logo on page '%s' is a link named vouch", async (page) => {
  hub();
  open(page);
  const link = await screen.findByRole("link", { name: "vouch" });
  expect(link.querySelector("svg")!.getAttribute("aria-hidden")).toBe("true");
});

test("a run is called a test, because the log does not say which", async () => {
  hub({ "/log?after=-1": { entries: [entry(0, "run_attack", { actor: "operator" })] } });
  open("log");
  expect(await screen.findByText("Ran a test")).toBeTruthy();
});

test("the alerts panel closes when the page changes", async () => {
  hub();
  await enterAsOperator();
  open("network");
  fireEvent.click(await screen.findByRole("button", { name: /Alerts/ }));
  expect(screen.getByText(/No alerts/)).toBeTruthy();
  location.hash = "#/log";
  await vi.waitFor(() => expect(screen.queryByText(/No alerts/)).toBeNull());
});

const taskIn = (state: string) => ({
  "/tasks": { tasks: [{ task_id: "t1", state, probation: false, mode: "replay" }] },
  "/tasks/t1": {
    task_id: "t1", state, lead_id: null, mode: "replay", note: null, reused: null,
    report: { text: "words" }, steps: [], choices: [], reviews: [],
  },
  "/tasks/t1/story": {
    title: "T", report: "R", logs: [], error_before: 68.75, restoring: {}, fix: null,
    error_after: null, events: [],
  },
});

test("a task that waits for a decision says so under the steps", async () => {
  const line = "Your decision is needed. Go to step 6 ↓";
  hub(taskIn("approval"));
  await enterAsOperator();
  open("task");
  expect(await screen.findByText(line)).toBeTruthy();
  expect(screen.getByRole("status").textContent).toBe(line);
  expect(screen.getByText("Written by AI, not checked")).toBeTruthy();
  expect(screen.getByText("Checked by code")).toBeTruthy();
});

test("a scripted report is not called AI", async () => {
  const task = taskIn("approval");
  hub({ ...task, "/tasks/t1": { ...task["/tasks/t1"], mode: "scripted" } });
  open("task");
  expect(await screen.findByText("Written by a script, not checked")).toBeTruthy();
});

test.each(["approved", "rejected"])("a task that was %s finishes with two buttons", async (state) => {
  hub(taskIn(state));
  open("task");
  expect(await screen.findByText("That’s the whole job: found, checked and decided.")).toBeTruthy();
  const cheat = screen.getByRole("link", { name: "Try to cheat it →" });
  expect(cheat.getAttribute("href")).toBe("#/attacks");
  const scores = screen.getByRole("link", { name: "See the agents’ scores" });
  expect(scores.getAttribute("href")).toBe("#/network");
});

describe("following a running task", () => {
  const step = (skill: string, output: object) => ({
    step_id: skill, skill, agent_id: "a", state: "done", attempt: 1, check_outcome: "passed",
    check_reason: "fine", signed_output: { body: { output } },
  });
  const running = () => {
    const task = taskIn("reporting");
    return { ...task, "/tasks/t1": { ...task["/tasks/t1"], report: null, steps: [
      step("root-cause", { cause_setting: "x", evidence: [] }),
      step("fix-verification", { verdict: "agree", fix: {} }),
    ] } };
  };
  const there = (number: number) => document.getElementById(`step-${number}`);
  const start = async () => {
    hub(running());
    open("task");
    await screen.findByText("Following the recording");
  };

  afterEach(() => vi.useRealTimers());

  test("a replay shows one stage at a time, four seconds each", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    await start();
    expect(there(1)).toBeTruthy();
    expect(there(2)).toBeNull();
    await vi.advanceTimersByTimeAsync(4000);
    expect(there(2)).toBeTruthy();
    expect(there(3)).toBeNull();
    await vi.advanceTimersByTimeAsync(4000);
    expect(there(3)).toBeTruthy();
    expect(there(4)).toBeNull();
  });

  test("Show everything reveals all stages and stops following", async () => {
    await start();
    fireEvent.click(screen.getByRole("button", { name: "Show everything" }));
    expect(there(6)).toBeTruthy();
    expect(screen.queryByText("Following the recording")).toBeNull();
  });

  test.each([
    ["scrolls", () => fireEvent.wheel(window)],
    ["presses an arrow key", () => fireEvent.keyDown(window, { key: "ArrowDown" })],
    ["clicks a step box", () => fireEvent.click(screen.getByRole("button", { name: /Problem$/ }))],
  ])("stops when the visitor %s", async (_what, move) => {
    await start();
    move();
    expect(screen.getByRole("button", { name: "Follow again" })).toBeTruthy();
    expect(there(2)).toBeNull(); // stopping is not the same as showing everything
  });

  test("a finished task is shown all at once and not followed", async () => {
    hub(taskIn("approval"));
    open("task");
    await screen.findByText("Checked by code");
    expect(there(2)).toBeTruthy();
    expect(screen.queryByRole("button", { name: /Show everything|Follow again/ })).toBeNull();
  });
});

test("a backed agent's card says who backs it", async () => {
  const vouchers = [{ agent_id: "did:key:b", name: "cause-finder", skill: "root-cause", state: "open" }];
  hub({ "/agents": { agents: [{ ...agent("newcomer", "probation"), vouchers }] } });
  open("network");
  expect(await screen.findByText("Backed by cause-finder")).toBeTruthy();
});

test("vouching is on the Network page and the Attack Lab holds only attacks", async () => {
  const calls = hub();
  await enterAsOperator();
  const lab = open("attacks");
  await screen.findByText(/Run it yourself to check/);
  expect(screen.queryByText(/newcomer|dishonest AI/i)).toBeNull();
  lab.unmount();
  open("network");
  expect(await screen.findByRole("heading", { name: "Vouch for a newcomer" })).toBeTruthy();
  fireEvent.click(screen.getByRole("button", { name: "Run: bad newcomer" }));
  await vi.waitFor(() => expect(calls).toContain("POST /attacks"));
});

test("revoking asks first and only then tells the hub", async () => {
  const calls = hub({
    "/agents": { agents: [agent("cause-finder")] },
    "/agents/did:key:cause-finder/history": { changes: [] },
  });
  await enterAsOperator();
  open("network");
  fireEvent.click(await screen.findByText("History and controls"));
  const revoke = () => calls.filter((c) => c.endsWith("/revoke"));

  fireEvent.click(screen.getByText(/Revoke key/));
  fireEvent.click(screen.getByText("Keep it"));
  expect(revoke()).toEqual([]);

  fireEvent.click(screen.getByText(/Revoke key/));
  fireEvent.click(screen.getByText("Revoke it"));
  await vi.waitFor(() => expect(revoke()).toEqual(["POST /agents/did:key:cause-finder/revoke"]));
});

test("a visitor who is not the operator gets no controls", async () => {
  hub({ "/agents": { agents: [agent("cause-finder")] } });
  open("network");
  fireEvent.click(await screen.findByText("History and controls"));
  expect(screen.queryByText(/Revoke key/)).toBeNull();
  expect(screen.queryByText(/Stop all/)).toBeNull();
});

describe("the landing page's watch button", () => {
  const press = async () => fireEvent.click(
    await screen.findByRole("link", { name: "Watch AI agents solve a problem" }));
  const lead = { ...agent("triage-lead") };
  const agentsReady = { "/agents": { agents: [{ ...lead, skills: { "log-triage": lead.skills["root-cause"] } }] } };
  const oneTask = { "/tasks": { tasks: [{ task_id: "t1", state: "approval", probation: false, mode: "replay" }] }, "/tasks/t1": false };

  afterEach(() => forgetOperator());

  test("signs in and starts the first task in one press, with nothing in the address", async () => {
    const calls = hub(agentsReady);
    open("");
    await press();
    await vi.waitFor(() => expect(calls).toContain("POST /tasks"));
    expect(calls).toContain("POST /auth/demo-operator");
    expect(location.hash).toBe("#/task");
  });

  test.each([
    ["a task already exists", oneTask],
    ["the view is read-only", { "/status": { mode: "replay", stop_all: false, demo: false, view: true, online: [] } }],
  ])("only opens the Task page when %s", async (_why, answers) => {
    const calls = hub({ ...agentsReady, ...answers });
    open("");
    await press();
    await screen.findByRole("heading", { name: /AI agents check/ });
    await new Promise((done) => setTimeout(done, 50));
    expect(calls.filter((call) => call.startsWith("POST"))).toEqual([]);
  });

  test("opening the Task page by its address signs nobody in", async () => {
    const calls = hub(agentsReady);
    open("task");
    await screen.findByRole("button", { name: "Watch AI agents solve a problem" });
    expect(calls.filter((call) => call.startsWith("POST"))).toEqual([]);
  });
});
