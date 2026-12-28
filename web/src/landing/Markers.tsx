import { useEffect, useState } from "react";
import { goTo } from "./hooks";

const SECTIONS = [
  ["start", "Start"], ["identity", "Identity and proof"], ["how", "How it works"], ["hub", "The hub"],
  ["task", "One task"], ["attacks", "Attacks"], ["reviews", "Reviews"], ["test", "Test it"], ["gaps", "Known gaps"],
];

/* The last section whose top has passed the upper part of the screen. */
function sectionNow(): string {
  const page = document.documentElement;
  if (page.scrollHeight > innerHeight && scrollY + innerHeight >= page.scrollHeight - 2) return "gaps";
  const passed = SECTIONS.filter(([id]) => {
    const top = document.getElementById(id)?.getBoundingClientRect().top;
    return top !== undefined && top <= innerHeight * 0.4;
  });
  return passed.length ? passed[passed.length - 1][0] : "start";
}

export function Markers() {
  const [current, setCurrent] = useState("start");
  useEffect(() => {
    const follow = () => setCurrent(sectionNow());
    addEventListener("scroll", follow, { passive: true });
    return () => removeEventListener("scroll", follow);
  }, []);
  const jump = (id: string) => (event: React.MouseEvent) => {
    event.preventDefault();
    goTo(id);
    setCurrent(id);
  };
  return (
    <nav className="lp-markers" aria-label="Sections">
      {SECTIONS.map(([id, label]) => (
        <a key={id} href={`#${id}`} aria-label={label} title={label} onClick={jump(id)}
          aria-current={current === id ? "location" : undefined} />
      ))}
    </nav>
  );
}
