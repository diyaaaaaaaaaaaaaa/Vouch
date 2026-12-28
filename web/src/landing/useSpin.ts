import { PointerEvent, RefObject, useEffect, useRef } from "react";

const CRUISE = 10; // degrees a second when turning by itself
const PER_PIXEL = 0.4; // degrees for each pixel dragged
const DROP = 110; // pixels the front of the ring sits below the hub

/* Puts every card in its place on the ring. The back of the ring is paler. */
function place(ring: HTMLElement, angle: number) {
  const cards = ring.querySelectorAll<HTMLElement>(".lp-card");
  const radius = Math.min(300, ring.clientWidth * 0.36);
  cards.forEach((card, index) => {
    const at = angle + (index * 360) / cards.length;
    const near = Math.cos((at * Math.PI) / 180); // 1 in front, -1 at the back
    card.style.transform = `translate3d(0, ${near * DROP}px, 0) rotateY(${at}deg) translateZ(${radius}px)`;
    card.style.setProperty("--near", `${100 + Math.min(0, near) * 60}%`);
  });
}

/* Turns the ring outside React, so a frame never re-renders the page. */
export function useSpin(ring: RefObject<HTMLDivElement | null>, turning: boolean, running: boolean, count: number) {
  const spin = useRef({ angle: 0, speed: 0, goal: null as number | null, x: 0, at: 0, held: false });
  const cruise = useRef(turning);
  cruise.current = turning;

  useEffect(() => {
    if (ring.current) place(ring.current, spin.current.angle);
    if (!running) return;
    let frame = 0;
    let last = performance.now();
    const step = (now: number) => {
      const state = spin.current;
      const seconds = Math.min(0.05, (now - last) / 1000);
      last = now;
      if (state.goal !== null) {
        state.angle += (state.goal - state.angle) * Math.min(1, seconds * 8);
        if (Math.abs(state.goal - state.angle) < 0.1) state.goal = null;
      } else if (!state.held) {
        // Eases towards the cruising speed, or towards rest: a flick slows down naturally.
        state.speed += ((cruise.current ? CRUISE : 0) - state.speed) * Math.min(1, seconds * 2);
        state.angle += state.speed * seconds;
      }
      if (ring.current) place(ring.current, state.angle);
      frame = requestAnimationFrame(step);
    };
    frame = requestAnimationFrame(step);
    return () => cancelAnimationFrame(frame);
  }, [ring, running, count]);

  const release = () => {
    const state = spin.current;
    if (state.held && performance.now() - state.at > 100) state.speed = 0; // held still, then let go
    state.held = false;
  };
  return {
    turnBy(degrees: number) {
      const state = spin.current;
      state.speed = 0;
      state.goal = (state.goal ?? state.angle) + degrees;
    },
    drag: {
      onPointerDown(event: PointerEvent) {
        event.preventDefault(); // no text selection, and a mouse drag does not take focus
        event.currentTarget.setPointerCapture?.(event.pointerId);
        Object.assign(spin.current, { held: true, speed: 0, goal: null, x: event.clientX, at: performance.now() });
      },
      onPointerMove(event: PointerEvent) {
        const state = spin.current;
        if (!state.held) return;
        const now = performance.now();
        const moved = (event.clientX - state.x) * PER_PIXEL;
        state.angle += moved;
        state.speed = Math.max(-360, Math.min(360, moved / Math.max(0.016, (now - state.at) / 1000)));
        state.x = event.clientX;
        state.at = now;
      },
      onPointerUp: release,
      onPointerCancel: release, // a vertical swipe: the browser scrolls the page instead
    },
  };
}
