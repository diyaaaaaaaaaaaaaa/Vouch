import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
import { enterAsOperator, forgetOperator } from "../api";
import { App } from "../App";

// Vitest empties imported CSS, so the file is read as text.
declare const process: { getBuiltinModule(name: string): any };
const css: string = process.getBuiltinModule("node:fs").readFileSync("src/landing/landing.css", "utf8");

const LONG = "very-long-word".repeat(300);

function hub(extra: Record<string, unknown> = {}) {
  const answers: Record<string, unknown> = {
    "/status": { mode: "replay", stop_all: false, demo: true, online: [] },
    "/agents": { agents: [] },
    "/attacks": { running: null, error: "", results: {} },
    "/log?after=-1": { entries: [] },
    ...extra,
  };
  vi.stubGlobal("fetch", vi.fn(async (path: string) =>
    new Response(JSON.stringify(answers[path] ?? {}), { status: 200 })));
}

function open() {
  location.hash = "";
  window.scrollTo = () => {};
  return render(<App />);
}

const agent = (name: string, reviews = 0) => ({
  profile: { agent_id: `did:key:${name}`, name, description: "", skills: ["root-cause"], permissions: [] },
  owner_name: "Test owner",
  status: "active",
  overall_score: 57.1,
  skills: {},
  paused_by: null,
  reviews_received: Array.from({ length: reviews }, (_, i) => ({
    job_id: `${name}-${i}`, reviewer_id: "did:key:x", reviewee_id: `did:key:${name}`,
    value: 80, reason: `reason ${i} ${name}`,
  })),
});

afterEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  vi.useRealTimers();
});

const lessMovement = () => vi.stubGlobal("matchMedia", (query: string) => ({
  matches: query.includes("reduced-motion"), addEventListener() {}, removeEventListener() {},
}));

/* jsdom has no canvas: a pen that accepts every call, so the drawing code runs. */
function pen() {
  const calls: string[] = [];
  const context = new Proxy({} as Record<string, unknown>, {
    get: (_, name: string) => (...args: unknown[]) => {
      calls.push(name === "fillText" ? `text ${args[0]}` : name);
      return { width: 40 };
    },
    set: () => true,
  });
  vi.spyOn(HTMLCanvasElement.prototype, "getContext").mockReturnValue(context as never);
  vi.spyOn(HTMLElement.prototype, "clientWidth", "get").mockReturnValue(1440);
  vi.spyOn(HTMLElement.prototype, "clientHeight", "get").mockReturnValue(900);
  return calls;
}

const five = { "/agents": { agents: ["a", "b", "c", "d", "e", "f"].map((name) => agent(name)) } };

describe("the landing page", () => {
  afterEach(() => vi.restoreAllMocks());

  test("the hero has the claim, the section list, two buttons and two outside links", () => {
    hub();
    open();
    expect(screen.getByRole("heading", { level: 1 }).textContent).toBe("Trust is earned, not claimed.");
    const list = screen.getByRole("navigation", { name: "Sections" });
    expect(list.querySelectorAll("a")).toHaveLength(7);
    expect(screen.getByRole("link", { name: "Watch AI agents solve a problem" })).toBeTruthy();
    expect(screen.getByRole("link", { name: "Explore the network" }).getAttribute("href")).toBe("#/network");
    for (const link of screen.getAllByRole("link", { name: /^(GitHub|LinkedIn)$/ })) {
      expect(link.getAttribute("target")).toBe("_blank");
      expect(link.getAttribute("rel")).toBe("noopener noreferrer");
    }
    expect(screen.queryByRole("link", { name: "Open dashboard" })).toBeNull();
    expect(screen.queryByRole("table")).toBeNull();
  });

  test("the seven sections come in order, and the list goes to each without changing the address", () => {
    hub();
    const view = open();
    const labels = [...view.container.querySelectorAll(".lp-label")].map((label) => label.textContent);
    expect(labels).toEqual(["01 Identity and proof", "02 How it works", "03 The hub",
      "04 One problem, solved", "05 Attacks", "06 Check it yourself"]); // the seventh is its heading
    for (const link of view.container.querySelectorAll<HTMLAnchorElement>(".lp-toc a")) {
      const section = document.getElementById(link.getAttribute("href")!.slice(1))!;
      section.scrollIntoView = vi.fn();
      fireEvent.click(link);
      expect(section.scrollIntoView).toHaveBeenCalled();
    }
    expect(location.hash).toBe("");
  });

  test("with an empty hub every section says something true", async () => {
    hub();
    open();
    expect(await screen.findByText("No agents connected yet.")).toBeTruthy();
    expect(await screen.findByText("No log entries yet.")).toBeTruthy();
    expect(screen.getAllByText("Our tested result")).toHaveLength(3);
    expect(screen.getAllByText("1 of 3")).toHaveLength(2);
    expect(screen.getByText("2 of 3")).toBeTruthy();
    expect(screen.getByText("4 of our 9 attack runs get through. We show them.")).toBeTruthy();
  });

  test("a later good result does not hide a bad one", async () => {
    const run = (result: string, finished_ms: number) => ({ result, finished_ms });
    hub({ "/attacks": { running: null, error: "", results: {
      "fake-reviews/gap": run("GOT THROUGH", 1), "fake-reviews/basic": run("BLOCKED", 2),
    } } });
    open();
    expect(await screen.findByText(/Your latest run, basic/)).toBeTruthy();
    expect(screen.getByText("2 of 3")).toBeTruthy();
  });

  test("check it yourself links to the three pages and the README", () => {
    hub();
    const view = open();
    expect([...view.container.querySelectorAll(".lp-rows a")].map((a) => a.getAttribute("href")))
      .toEqual(["#/task", "#/attacks", "#/log", "https://github.com/diyaaaaaaaaaaaaaa/Vouch#readme"]);
  });

  test("an operator can stop everything, and a visitor cannot", async () => {
    hub();
    open();
    await screen.findByText("Demo: recorded AI answers");
    expect(screen.queryByRole("button", { name: /Stop all/ })).toBeNull();
    cleanup();
    await enterAsOperator().catch(() => {});
    hub({ "/auth/demo-operator": { token: "t" } });
    await enterAsOperator();
    open();
    expect(await screen.findByRole("button", { name: /Stop all/ })).toBeTruthy();
    forgetOperator();
  });

  test("the tabs work by keyboard", () => {
    hub();
    open();
    const first = screen.getByRole("tab", { name: "Identity" });
    fireEvent.keyDown(first, { key: "ArrowDown" });
    const second = screen.getByRole("tab", { name: "Hiring" });
    expect(second.getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(second);
  });

  test("the canvas draws up to five agents by number, hidden from screen readers", async () => {
    const calls = pen();
    hub(five);
    const view = open();
    await screen.findByRole("list", { name: "Agents on the network" });
    await vi.waitFor(() => expect(calls).toContain("text Agent 5"));
    expect(calls).not.toContain("text Agent 6");
    expect(view.container.querySelector("canvas")!.getAttribute("aria-hidden")).toBe("true");
  });

  test("the canvas stops when paused, when hidden and when the page is left", () => {
    pen();
    const asked = vi.spyOn(window, "requestAnimationFrame").mockReturnValue(7);
    const stopped = vi.spyOn(window, "cancelAnimationFrame");
    hub();
    const view = open();
    expect(asked).toHaveBeenCalled();
    asked.mockClear();
    fireEvent.click(screen.getByRole("button", { name: "Pause the background" }));
    expect(asked).not.toHaveBeenCalled();
    fireEvent.click(screen.getByRole("button", { name: "Play the background" }));
    expect(asked).toHaveBeenCalledTimes(1);
    const hidden = vi.spyOn(document, "hidden", "get").mockReturnValue(true);
    asked.mockClear();
    fireEvent(document, new Event("visibilitychange"));
    expect(asked).not.toHaveBeenCalled();
    hidden.mockReturnValue(false);
    stopped.mockClear();
    view.unmount();
    expect(stopped).toHaveBeenCalledWith(7);
  });

  test("with reduced motion the canvas is one still picture and the steps are listed", () => {
    lessMovement();
    const calls = pen();
    const asked = vi.spyOn(window, "requestAnimationFrame");
    hub();
    const view = open();
    expect(calls).toContain("clearRect");
    expect(asked).not.toHaveBeenCalled();
    expect(screen.queryByRole("button", { name: /the background/ })).toBeNull();
    expect(view.container.querySelector(".lp-pulse, .lp-track")).toBeNull();
    expect(view.container.querySelectorAll(".lp-listed li")).toHaveLength(5);
  });

  test("flat and square: no gradients, shadows or rounded corners", () => {
    expect(css).not.toMatch(/gradient|shadow/);
    expect(css).not.toMatch(/border-radius: [1-9]/);
  });

  const entry = (index: number, actor: string) =>
    ({ index, actor, action: "submit", text: `entry ${index} happened`, details: {} });
  const logged = (...entries: object[]) => ({
    "/agents": { agents: [agent("cause-finder")] }, "/log?after=-1": { entries },
  });

  test("the hub shows the latest five real entries and can be paused", async () => {
    hub(logged(...[1, 2, 3, 4, 5, 6, 7].map((n) => entry(n, "did:key:cause-finder"))));
    open();
    const list = await screen.findByRole("list", { name: "Latest log entries" });
    expect([...list.children].map((row) => row.textContent)).toEqual([3, 4, 5, 6, 7].map((n) => `entry ${n} happened`));
    expect(screen.getByRole("list", { name: "Agents on the network" }).children).toHaveLength(1);
    fireEvent.click(screen.getByRole("button", { name: "Pause the animation" }));
    expect(screen.getByRole("button", { name: "Play the animation" })).toBeTruthy();
  });

  test("agents are numbered in hub order, in the list and in the log's sentences", async () => {
    hub({
      "/agents": { agents: [agent("lead"), agent("cause-finder")] },
      "/log?after=-1": { entries: [{ ...entry(1, "did:key:lead"),
        text: "lead chose cause-finder, because a leading cause-finder-2 is not it." }] },
    });
    const view = open();
    expect(await screen.findByText("From the real log, with agents numbered")).toBeTruthy();
    expect(await screen.findByText(
      "Agent 1 chose Agent 2, because a leading cause-finder-2 is not it.")).toBeTruthy();
    expect([...screen.getByRole("list", { name: "Agents on the network" }).children].map((row) => row.textContent))
      .toEqual(["Agent 1", "Agent 2"]);
  });

  test("the square walks the entries in order and lights each row", async () => {
    vi.useFakeTimers();
    hub(logged(entry(1, "did:key:cause-finder"), entry(2, "hub")));
    const view = open();
    const lit = () => view.container.querySelector('[data-lit="true"]')?.textContent;
    // One act per leg: the next timer is set only after React has redrawn.
    const leg = () => act(() => vi.advanceTimersByTimeAsync(900));
    await act(() => vi.advanceTimersByTimeAsync(10));
    expect(lit()).toBeUndefined();
    await leg(); // the agent to the hub
    await leg(); // the hub to the row
    expect(lit()).toBe("entry 1 happened");
    await leg(); // entry 2 was not made by an agent, so it starts at the hub
    expect(view.container.querySelector(".lp-pulse")!.getAttribute("data-moving")).toBe("true");
    await leg();
    expect(lit()).toBe("entry 2 happened");
  });

  test("the five steps follow the scroll, and a name goes to its step", () => {
    hub();
    const view = open();
    const scroll = window.scrollTo = vi.fn();
    const track = view.container.querySelector<HTMLElement>(".lp-track")!;
    Object.defineProperty(track.firstElementChild, "offsetHeight", { value: 800 });
    const at = (top: number) => {
      track.getBoundingClientRect = () => ({ top, height: 3800 }) as DOMRect;
      fireEvent.scroll(window);
      return view.container.querySelector("[aria-current=step] span")!.textContent;
    };
    expect([at(500), at(-700), at(-2900), at(-9000), at(0)])
      .toEqual(["Hiring", "Challenge", "Decision", "Decision", "Hiring"]);
    fireEvent.click(screen.getByRole("button", { name: "Proof" }));
    expect(scroll).toHaveBeenCalledWith({ top: 1500 });
    expect(screen.queryByRole("button", { name: /(Previous|Next) step/ })).toBeNull();
  });

  test("Limitations opens a panel, keeps focus in it and gives it back", () => {
    hub();
    open();
    const opener = screen.getByRole("button", { name: "Limitations" });
    for (const shut of [
      () => fireEvent.click(screen.getByRole("button", { name: "Close" })),
      () => fireEvent.keyDown(document, { key: "Escape" }),
      () => fireEvent.click(screen.getByRole("dialog").parentElement!),
    ]) {
      fireEvent.click(opener);
      const panel = screen.getByRole("dialog", { name: "Limitations" });
      expect(panel.querySelectorAll("li")).toHaveLength(6);
      expect(document.activeElement).toBe(screen.getByRole("button", { name: "Close" }));
      fireEvent.keyDown(document, { key: "Tab" });
      expect(document.activeElement).toBe(screen.getByRole("button", { name: "Close" }));
      shut();
      expect(screen.queryByRole("dialog")).toBeNull();
      expect(document.activeElement).toBe(opener);
    }
  });
});
