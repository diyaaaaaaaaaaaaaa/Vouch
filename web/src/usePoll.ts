import { useEffect, useState } from "react";

export type Poll<T> = { data: T | null; down: boolean };

/* Asks every second, and not at all while the tab is hidden. */
export function usePoll<T>(load: () => Promise<T>, key: string, every = 1000): Poll<T> {
  const [state, setState] = useState<Poll<T> & { key: string }>({ data: null, down: false, key });

  useEffect(() => {
    let alive = true;
    let busy = false;
    const tick = async () => {
      if (busy || document.hidden) return;
      busy = true;
      try {
        const data = await load();
        if (alive) setState({ data, down: false, key });
      } catch {
        // Keep the last picture, and say the hub is not answering.
        if (alive) setState((old) => ({ data: old.key === key ? old.data : null, down: true, key }));
      }
      busy = false;
    };
    tick();
    const timer = setInterval(tick, every);
    document.addEventListener("visibilitychange", tick);
    return () => {
      alive = false;
      clearInterval(timer);
      document.removeEventListener("visibilitychange", tick);
    };
    // "load" changes on every render; "key" says when the question really changes.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, every]);

  return state.key === key ? state : { data: null, down: false };
}
