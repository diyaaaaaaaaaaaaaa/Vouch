/* Keeps a running task in view, one stage at a time. It only paces and scrolls the display:
   the data is the hub's and nothing is sent to it. */
import { useEffect, useRef, useState } from "react";
import type { Task } from "./types";

const REPLAY_MS = 4000; // a recording arrives faster than anyone can read
const LIVE_MS = 2000; // only felt when two stages happen at the same moment
const OUR_SCROLL_MS = 1200; // how long a smooth scroll of ours may take
const MOVING_KEYS = ["ArrowUp", "ArrowDown", "PageUp", "PageDown", "Home", "End", " ", "Tab"];
export const LAST = 5; // "A person decides", counting from 0

/* The last stage that really has something to show. */
export function reached(task: Task): number {
  if (task.report) return LAST;
  const of = (skill: string) => task.steps.filter((s) => s.skill === skill);
  if (of("fix-verification").some((s) => s.check_outcome !== null)) return 4; // proof and trust
  if (of("root-cause").some((s) => s.signed_output)) return 2;
  return task.choices.length > 0 ? 1 : 0;
}

/* The navbar covers the top of the window only where it sticks. */
export function navHeight(): number {
  const nav = document.querySelector<HTMLElement>("header.nav");
  return nav && getComputedStyle(nav).position === "sticky" ? nav.offsetHeight : 0;
}

/* Puts a stage's heading just below the navbar and the bar. Focus stays where it is. */
function bringIntoView(stage: number) {
  const section = document.getElementById(`step-${stage + 1}`);
  if (!section) return;
  const bar = document.querySelector<HTMLElement>(".followbar")?.offsetHeight ?? 0;
  const box = section.getBoundingClientRect();
  let top = box.top + window.scrollY - navHeight() - bar;
  // On a small screen the decision's buttons matter more than its heading.
  if (stage === LAST) top = Math.max(top, box.bottom + window.scrollY - window.innerHeight);
  const calm = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
  window.scrollTo({ top, behavior: calm ? "auto" : "smooth" });
}

/* running: the task was still being worked on when this page first showed it. */
export function useFollow(task: Task, running: boolean, interrupted: boolean) {
  const [on] = useState(running);
  const [following, setFollowing] = useState(running);
  const [everything, setEverything] = useState(!running);
  const [at, setAt] = useState(0);
  const since = useRef(Date.now());
  const oursUntil = useRef(0);
  const goal = reached(task);
  const paced = on && !everything && task.mode === "replay";

  useEffect(() => {
    if (at >= goal) return;
    const wait = everything ? 0 : since.current + (paced ? REPLAY_MS : LIVE_MS) - Date.now();
    const timer = setTimeout(() => {
      since.current = Date.now();
      setAt(everything ? goal : at + 1);
    }, Math.max(0, wait));
    return () => clearTimeout(timer);
  }, [at, goal, everything, paced]);

  // A message for a person is never paced, and the page stops moving so it can be read.
  useEffect(() => {
    if (!interrupted) return;
    setEverything(true);
    if (!following) return; // the visitor is reading somewhere else: do not move them
    setFollowing(false);
    document.querySelector(".needs-you")?.scrollIntoView?.({ block: "center" });
  }, [interrupted, following]);

  useEffect(() => {
    if (!following || interrupted) return;
    oursUntil.current = Date.now() + OUR_SCROLL_MS;
    bringIntoView(at);
  }, [following, at]);

  // Any move by the visitor ends following. The scroll check is for a dragged scrollbar.
  useEffect(() => {
    if (!following) return;
    const stop = () => setFollowing(false);
    const key = (event: KeyboardEvent) => MOVING_KEYS.includes(event.key) && stop();
    let settled: number | null = null;
    const scrolled = () => {
      if (Date.now() < oursUntil.current) settled = null;
      else if (settled === null) settled = window.scrollY;
      else if (Math.abs(window.scrollY - settled) > 40) stop();
    };
    window.addEventListener("wheel", stop, { passive: true });
    window.addEventListener("touchmove", stop, { passive: true });
    window.addEventListener("keydown", key);
    window.addEventListener("scroll", scrolled, { passive: true });
    return () => {
      window.removeEventListener("wheel", stop);
      window.removeEventListener("touchmove", stop);
      window.removeEventListener("keydown", key);
      window.removeEventListener("scroll", scrolled);
    };
  }, [following]);

  return {
    on, following, everything, at,
    behind: paced && at < goal, // the screen has not caught up with the task yet
    visible: paced ? at : LAST, // the last stage whose content is shown
    stop: () => setFollowing(false),
    again: () => setFollowing(true),
    showAll: () => { setFollowing(false); setEverything(true); },
  };
}
