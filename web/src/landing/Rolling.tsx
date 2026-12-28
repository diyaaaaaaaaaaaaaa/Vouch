import { useEffect, useState } from "react";
import { lessMotion } from "./hooks";

const DIGITS = [..."0123456789"];
const rolled = new Set<string>(); // numbers that have had their first roll since the page loaded

/* One column of 0-9, slid up to the wanted digit. */
function Digit({ digit }: { digit: number }) {
  return (
    <span className="lp-digit">
      <span style={{ transform: `translateY(${-digit * 10}%)` }}>
        {DIGITS.map((d) => <i key={d}>{d}</i>)}
      </span>
    </span>
  );
}

/* Rolls from zero the first time; later only the digits that change move.
   "room" is the width kept, in characters. Screen readers get the final value. */
export function Rolling({ name, value, room }: { name: string; value: string | null; room: number }) {
  const [started, setStarted] = useState(() => lessMotion() || rolled.has(name));
  useEffect(() => {
    if (started || value === null) return;
    const frame = requestAnimationFrame(() => { rolled.add(name); setStarted(true); });
    return () => cancelAnimationFrame(frame);
  }, [name, value, started]);
  const text = value ?? "–";
  return (
    <span className="lp-rolling" style={{ minWidth: `${room}ch` }}>
      <span className="lp-sr">{text}</span>
      <span aria-hidden="true">
        {[...text].map((mark, index) => {
          const key = text.length - index; // counted from the right, so 9 to 10 keeps its column
          return /\d/.test(mark)
            ? <Digit key={key} digit={started ? Number(mark) : 0} />
            : <span key={key}>{mark}</span>;
        })}
      </span>
    </span>
  );
}
