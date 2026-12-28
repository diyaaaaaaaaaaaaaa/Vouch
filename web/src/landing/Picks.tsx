/* The list beside a screenshot: each choice is a title, and the chosen one explains itself. */
export type Pick = { id: string; title: string; say: string };

export const PickText = ({ id, pick }: { id: string; pick: Pick }) => (
  <>
    <span id={`${id}-name`}>{pick.title}</span>
    <span id={`${id}-say`} className="lp-say">{pick.say}</span>
  </>
);
