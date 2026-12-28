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
    "": /agents appear here once the network is running/i,
    network: /No agents yet/,
    task: /No task yet/,
    attacks: /Run it to see what happens/,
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
        entries: [{ index: 0, time_ms: 0, actor: "hub", action: "check", reason: LONG, details: {} }],
      },
    });
    const view = open(page);
    await screen.findByText(/REPLAY/);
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

test("a repeated log entry says how often it came again", async () => {
  hub({
    "/log?after=-1": {
      entries: [{ index: 0, time_ms: 0, actor: "hub", action: "refused_action", reason: "bad request",
        details: { repeats: 4 } }],
    },
  });
  open("log");
  expect(await screen.findByText(/Repeated 4 more times/)).toBeTruthy();
});

test.each(["active", "probation", "paused", "quarantined", "revoked"])(
  "the status %s is written as a word", async (status) => {
    hub({ "/agents": { agents: [agent("cause-finder", status)] } });
    open("network");
    expect(await screen.findByText(status)).toBeTruthy();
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
