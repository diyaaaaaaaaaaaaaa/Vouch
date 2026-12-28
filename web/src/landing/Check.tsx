import { README } from "./sections";
import { Section } from "./Section";

const ROWS = [
  ["Code decides, not an AI", "Start a task and read step 4, Proof.", "Run the demo →", "#/task"],
  ["The attacks are real runs", "Run any of them on a fresh network.", "Attack Lab →", "#/attacks"],
  ["Changes to the log are noticed", "Press Check the log.", "Activity log →", "#/log"],
  ["The AI answers are real", "Recorded Gemini answers. Add your own key to get fresh ones.", "README →", README],
];

export function Check() {
  return (
    <Section id="check">
      <h2>Don't take our word. <em>Check it yourself.</em></h2>
      <ul className="lp-rows">
        {ROWS.map(([title, say, action, href]) => (
          <li key={title}>
            <a href={href} {...(href === README ? { target: "_blank", rel: "noopener noreferrer" } : {})}>
              <h3>{title}</h3>
              <span>{say}</span>
              <b>{action}</b>
            </a>
          </li>
        ))}
      </ul>
    </Section>
  );
}
