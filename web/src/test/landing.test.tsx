import { act, cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, test, vi } from "vitest";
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
});

/* What a screen reader hears, and what the rolled digits end on. */
const finals = (view: ReturnType<typeof open>, inside: string) =>
  [...view.container.querySelectorAll(`${inside} .lp-rolling .lp-sr`)].map((e) => e.textContent);
const shown = (number: Element) => [...number.querySelector("[aria-hidden]")!.children]
  .map((part) => part.matches(".lp-digit")
    ? String(-parseInt((part.firstChild as HTMLElement).style.transform.replace("translateY(", "")) / 10 + 0)
    : part.textContent)
  .join("");

const lessMovement = () => vi.stubGlobal("matchMedia", (query: string) => ({
  matches: query.includes("reduced-motion"), addEventListener() {}, removeEventListener() {},
}));

describe("the landing page", () => {
  test("with an empty hub every section says something true", async () => {
    hub();
    const view = open();
    expect(await screen.findByText(/agents appear here once the network is running/)).toBeTruthy();
    expect(screen.getByText("No agents connected yet.")).toBeTruthy();
    expect(screen.getByText("No reviews yet. Start a task to see the first one.")).toBeTruthy();
    expect(screen.getAllByText("Not run here yet. Try it.")).toHaveLength(4);
    expect(view.container.querySelectorAll(".lp-review, .lp-agent")).toHaveLength(0);
  });

  test("with a stopped hub the totals show dashes, not zeroes", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => { throw new TypeError("no connection"); }));
    const view = open();
    expect(await screen.findByText(/The hub is not answering/)).toBeTruthy();
    expect(finals(view, ".lp-totals")).toEqual(["–", "–", "–"]);
  });

  test("real totals, and a later good result does not hide a bad one", async () => {
    const run = (result: string, finished_ms: number) => ({ result, finished_ms });
    hub({
      "/agents": { agents: [agent("cause-finder")] },
      "/log?after=-1": { entries: [{ action: "check" }, { action: "register" }, { action: "check" }] },
      "/attacks": { running: null, error: "", results: {
        "fake-reviews/gap": run("GOT THROUGH", 1), "fake-reviews/basic": run("BLOCKED", 2),
      } },
    });
    const view = open();
    expect(await screen.findByText("1 of 2 levels run got through")).toBeTruthy();
    await vi.waitFor(() => expect(finals(view, ".lp-totals")).toEqual(["1", "2", "3"]));
  });

  test("very long names are clamped in their rows and shown once", async () => {
    hub({ "/agents": { agents: [agent(LONG, 1)] } });
    const view = open();
    expect(await screen.findAllByTitle(LONG)).toBeTruthy();
    expect(view.container.querySelectorAll(".lp-agent")).toHaveLength(1);
    expect(view.container.querySelectorAll(".lp-review")).toHaveLength(1);
    expect(css).toContain("-webkit-line-clamp: 2");
  });

  test("every review is shown once", async () => {
    hub({ "/agents": { agents: [agent("cause-finder", 4)] } });
    const view = open();
    await screen.findByText("Written by AI agents, not people");
    expect(view.container.querySelectorAll(".lp-review")).toHaveLength(4);
  });

  test("scripted reviews are not called AI", async () => {
    hub({
      "/status": { mode: "scripted", stop_all: false, demo: true, online: [] },
      "/agents": { agents: [agent("cause-finder", 1)] },
    });
    open();
    expect(await screen.findByText("Written by scripted agents, not AI")).toBeTruthy();
  });

  test("in-page links leave the address alone, and the tabs work by keyboard", async () => {
    hub();
    open();
    fireEvent.click(screen.getAllByRole("link", { name: "Known gaps" })[0]); // the navbar one
    expect(location.hash).toBe("");
    const first = screen.getByRole("tab", { name: "Identity" });
    fireEvent.keyDown(first, { key: "ArrowRight" });
    const second = screen.getByRole("tab", { name: "Hiring" });
    expect(second.getAttribute("aria-selected")).toBe("true");
    expect(document.activeElement).toBe(second);
  });

  test("the sections come in the agreed order", () => {
    hub();
    const view = open();
    const labels = [...view.container.querySelectorAll(".lp-label")].map((label) => label.textContent);
    expect(labels).toEqual(["01 Identity and proof", "02 How it works", "03 The hub", "04 One task",
      "05 Attacks", "06 Reviews", "07 Known gaps"]);
  });

  test("flat and square: no gradients, glows, shadows or rounded corners", () => {
    expect(css).not.toMatch(/gradient|shadow|blur|text-align: center/);
    expect([...css.matchAll(/border-radius: ([^;]+);/g)].filter((m) => m[1] !== "0")).toEqual([]);
  });

  test("the ring can be paused and played", async () => {
    hub({ "/agents": { agents: [agent("cause-finder"), agent("cause-rival")] } });
    const view = open();
    const button = await screen.findByRole("button", { name: "Pause the ring" });
    const stage = view.container.querySelector(".lp-stage")!;
    expect(stage.getAttribute("data-turning")).toBe("true");
    fireEvent.click(button);
    expect(stage.getAttribute("data-turning")).toBe("false");
    fireEvent.click(screen.getByRole("button", { name: "Play the ring" }));
    expect(stage.getAttribute("data-turning")).toBe("true");
    expect(screen.getByRole("list", { name: "Agents on the network" }).children).toHaveLength(2);
  });

  test("scores and counts roll to their real values", async () => {
    hub({ "/agents": { agents: [agent("roll-check")] } });
    const view = open();
    await screen.findByRole("table");
    const score = view.container.querySelector(".lp-score .lp-rolling")!;
    expect(finals(view, ".lp-score")).toEqual(["57.1"]);
    await vi.waitFor(() => expect(shown(score)).toBe("57.1"));
  });

  test("with reduced motion nothing turns or rolls, and every value is final", async () => {
    lessMovement();
    hub({ "/agents": { agents: [agent("still-check")] } });
    const view = open();
    await screen.findByRole("table");
    expect(shown(view.container.querySelector(".lp-score .lp-rolling")!)).toBe("57.1");
    expect(view.container.querySelector(".lp-stage")).toBeNull();
    expect(screen.queryByRole("button", { name: /the ring/ })).toBeNull();
    expect(view.container.querySelectorAll(".lp-still .lp-card")).toHaveLength(1);
  });

  test("each section marker links to its section without changing the address", () => {
    hub();
    const view = open();
    const links = [...view.container.querySelectorAll<HTMLAnchorElement>(".lp-markers a")];
    expect(links).toHaveLength(9);
    for (const link of links) {
      const section = document.getElementById(link.getAttribute("href")!.slice(1))!;
      section.scrollIntoView = vi.fn();
      fireEvent.click(link);
      expect(section.scrollIntoView).toHaveBeenCalled();
      expect(link.getAttribute("aria-current")).toBe("location");
      expect(link.getAttribute("aria-label")).toBeTruthy();
    }
    expect(location.hash).toBe("");
  });
});
