import { useEffect, useRef } from "react";
import { lessMotion } from "./hooks";

/* The hero's moving network, ported from the approved design. The framed squares are
   the real agents; the small ones are decoration. A package of work travels one link,
   and whoever receives it lights up. */

type Node = { name?: string; hx: number; hy: number; x: number; y: number; size: number; phase: number; flash: number };
type Packet = { from: Node; to: Node; done: number; speed: number };
type Scene = { width: number; height: number; time: number; mouseX: number; mouseY: number; nodes: Node[]; packets: Packet[] };

// Where each agent floats, as fractions of the hero, and its size.
const PLACES = [[0.13, 0.2, 20], [0.36, 0.3, 22], [0.58, 0.17, 15], [0.66, 0.36, 20], [0.87, 0.2, 15]];
const PHONE_PLACES = [[0.12, 0.16, 16], [0.56, 0.13, 17.6], [0.34, 0.235, 12], [0.6, 0.3, 16]];
const [PHONE, AWAY, AMBER, BLUE] = [900, -9999, "#ffbe4a", "#2e5bff"];

const node = (x: number, y: number, size: number, name?: string): Node =>
  ({ name, hx: x, hy: y, x, y, size, phase: Math.random() * 6.3, flash: 0 });

/* The agents first, then a loose grid of small squares that keeps clear of them. */
function makeNodes(width: number, height: number, agents: number): Node[] {
  const places = width < PHONE ? PHONE_PLACES : PLACES;
  const nodes = places.slice(0, agents).map(([x, y, size], i) => node(x * width, y * height, size, `Agent ${i + 1}`));
  const gap = Math.sqrt((width * height) / Math.min(95, (width * height) / 15000));
  for (let gy = 78; gy < height; gy += gap) {
    for (let gx = 0; gx < width; gx += gap) {
      const x = gx + gap * (0.12 + Math.random() * 0.76);
      const y = gy + gap * (0.12 + Math.random() * 0.76);
      const onAgent = nodes.some((a) => a.name && x > a.hx - 60 && x < a.hx + 175 && Math.abs(y - a.hy) < 46);
      if (y <= height - 12 && !onAgent) nodes.push(node(x, y, 4 + Math.random() * 6));
    }
  }
  return nodes;
}

/* Each node drifts round its home and leans away from the pointer. */
function drift(scene: Scene, dt: number) {
  const t = scene.time;
  for (const n of scene.nodes) {
    const reach = n.name ? 10 : 22;
    let tx = n.hx + Math.sin(t * 0.22 + n.phase) * reach + Math.sin(t * 0.13 + n.phase * 2) * reach * 0.6;
    let ty = n.hy + Math.cos(t * 0.19 + n.phase) * reach * 0.8;
    const dx = tx - scene.mouseX;
    const dy = ty - scene.mouseY;
    const far = Math.hypot(dx, dy);
    if (far < 190) {
      const push = (1 - far / 190) * 60;
      tx += (dx / (far || 1)) * push;
      ty += (dy / (far || 1)) * push;
    }
    n.x += (tx - n.x) * Math.min(1, dt * 3);
    n.y += (ty - n.y) * Math.min(1, dt * 3);
    n.flash = Math.max(0, n.flash - dt * 1.1);
  }
}

type Link = [Node, Node, number]; // the two ends and how strong the line is

function links(scene: Scene): Link[] {
  const limit = Math.max(120, Math.min(235, scene.width * 0.135));
  const found: Link[] = [];
  scene.nodes.forEach((a, i) => scene.nodes.slice(i + 1).forEach((b) => {
    const reach = a.name || b.name ? limit * 1.3 : limit;
    const far = Math.hypot(a.x - b.x, a.y - b.y);
    if (far < reach) found.push([a, b, 1 - far / reach]);
  }));
  return found;
}

function send(scene: Scene, found: Link[], dt: number) {
  const most = scene.width < PHONE ? 7 : 20;
  if (scene.packets.length >= most || !found.length || Math.random() >= dt * 9) return;
  const [a, b] = found[(Math.random() * found.length) | 0];
  const forward = Math.random() < 0.5;
  scene.packets.push({ from: forward ? a : b, to: forward ? b : a, done: 0, speed: 0.45 + Math.random() * 0.35 });
}

function line(pen: CanvasRenderingContext2D, x1: number, y1: number, x2: number, y2: number) {
  pen.beginPath();
  pen.moveTo(x1, y1);
  pen.lineTo(x2, y2);
  pen.stroke();
}

function drawPackets(pen: CanvasRenderingContext2D, scene: Scene, dt: number) {
  scene.packets = scene.packets.filter((p) => {
    p.done += p.speed * dt;
    if (p.done >= 1) {
      p.to.flash = 1;
      return false;
    }
    const x = p.from.x + (p.to.x - p.from.x) * p.done;
    const y = p.from.y + (p.to.y - p.from.y) * p.done;
    pen.globalAlpha = 1;
    pen.strokeStyle = AMBER;
    pen.lineWidth = 2.5;
    line(pen, p.from.x, p.from.y, x, y);
    pen.fillStyle = AMBER;
    pen.fillRect(x - 4.5, y - 4.5, 9, 9);
    return true;
  });
}

function drawNode(pen: CanvasRenderingContext2D, n: Node) {
  pen.fillStyle = n.flash > 0 ? AMBER : "#fff";
  const size = n.size + n.flash * 5;
  pen.fillRect(n.x - size / 2, n.y - size / 2, size, size);
  if (!n.name) return;
  const frame = n.size + 16 + n.flash * 14;
  pen.strokeStyle = AMBER;
  pen.lineWidth = 2;
  pen.strokeRect(n.x - frame / 2, n.y - frame / 2, frame, frame);
  pen.font = "600 14px Inter";
  pen.textBaseline = "middle";
  const x = n.x + frame / 2 + 9;
  pen.fillStyle = BLUE;
  pen.globalAlpha = 0.85;
  pen.fillRect(x - 4, n.y - 11, pen.measureText(n.name).width + 8, 22);
  pen.globalAlpha = 1;
  pen.fillStyle = "#fff";
  pen.fillText(n.name, x, n.y + 1);
}

function frame(pen: CanvasRenderingContext2D, scene: Scene, dt: number) {
  scene.time += dt;
  drift(scene, dt);
  const found = links(scene);
  send(scene, found, dt);
  pen.clearRect(0, 0, scene.width, scene.height);
  pen.strokeStyle = "#fff";
  for (const [a, b, strength] of found) {
    pen.globalAlpha = Math.min(0.8, strength * (a.name || b.name ? 1 : 0.7));
    pen.lineWidth = a.name || b.name ? 1.5 : 1;
    line(pen, a.x, a.y, b.x, b.y);
  }
  drawPackets(pen, scene, dt);
  pen.globalAlpha = 1;
  scene.nodes.forEach((n) => drawNode(pen, n));
}

/* Sizes the canvas to the hero and settles a first picture. */
function setUp(canvas: HTMLCanvasElement, pen: CanvasRenderingContext2D, scene: Scene, agents: number) {
  const hero = canvas.parentElement!;
  const density = Math.min(devicePixelRatio || 1, 2);
  scene.width = hero.clientWidth;
  scene.height = hero.clientHeight;
  canvas.width = scene.width * density;
  canvas.height = scene.height * density;
  pen.setTransform(density, 0, 0, density, 0, 0);
  scene.nodes = makeNodes(scene.width, scene.height, agents);
  scene.packets = [];
  for (let i = 0; i < 60; i++) frame(pen, scene, 0.03);
}

export function NetworkCanvas({ agents, paused }: { agents: number; paused: boolean }) {
  const ref = useRef<HTMLCanvasElement>(null);
  const stopped = useRef(paused);
  const restart = useRef(() => {});
  stopped.current = paused;
  useEffect(() => restart.current(), [paused]);

  useEffect(() => {
    const canvas = ref.current!;
    const pen = canvas.getContext("2d");
    if (!pen) return;
    const hero = canvas.parentElement!;
    const scene: Scene = { width: 0, height: 0, time: 0, mouseX: AWAY, mouseY: AWAY, nodes: [], packets: [] };
    let request = 0;
    let last = 0;
    let onScreen = true;
    const still = lessMotion();
    const step = (now: number) => {
      frame(pen, scene, Math.min(0.05, (now - last) / 1000));
      last = now;
      request = requestAnimationFrame(step);
    };
    // One place decides whether frames are being asked for.
    const run = () => {
      cancelAnimationFrame(request);
      if (still || stopped.current || !onScreen || document.hidden) return;
      last = performance.now();
      request = requestAnimationFrame(step);
    };
    const resize = () => setUp(canvas, pen, scene, agents);
    const point = (event: PointerEvent) => {
      const box = hero.getBoundingClientRect();
      scene.mouseX = event.clientX - box.left;
      scene.mouseY = event.clientY - box.top;
    };
    const leave = () => { scene.mouseX = scene.mouseY = AWAY; };
    const watcher = typeof IntersectionObserver === "undefined" ? null
      : new IntersectionObserver(([entry]) => { onScreen = entry.isIntersecting; run(); });
    resize();
    // The names are drawn in Inter: draw them again once it has loaded.
    document.fonts?.ready.then(() => still && frame(pen, scene, 0));
    watcher?.observe(hero);
    addEventListener("resize", resize);
    document.addEventListener("visibilitychange", run);
    hero.addEventListener("pointermove", point);
    hero.addEventListener("pointerleave", leave);
    restart.current = run;
    run();
    return () => {
      cancelAnimationFrame(request);
      watcher?.disconnect();
      removeEventListener("resize", resize);
      document.removeEventListener("visibilitychange", run);
      hero.removeEventListener("pointermove", point);
      hero.removeEventListener("pointerleave", leave);
      restart.current = () => {};
    };
  }, [agents]);

  return <canvas ref={ref} className="lp-canvas" aria-hidden="true" />;
}
