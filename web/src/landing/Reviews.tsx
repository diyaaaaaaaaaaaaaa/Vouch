import type { CSSProperties } from "react";
import type { Agent, Review, Status } from "../types";
import { Section } from "./Section";

const MOST = 12;

const initials = (name: string) =>
  name.split("-").map((part) => part[0]).join("").slice(0, 2).toUpperCase() || "?";

function Card({ review, agents }: { review: Review; agents: Agent[] }) {
  const name = (id: string) => agents.find((a) => a.profile.agent_id === id)?.profile.name;
  const about = name(review.reviewee_id) ?? "an agent";
  const by = name(review.reviewer_id) ?? "an agent";
  return (
    <li className="lp-review">
      <span className="lp-initials" aria-hidden="true">{initials(about)}</span>
      <h3 title={about}>{about}</h3>
      <p className="lp-muted">Reviewed by {by}: {review.value > 0 ? "+" : ""}{review.value} out of 100</p>
      <blockquote>“{review.reason}”</blockquote>
    </li>
  );
}

/* Every card is a real review and appears once. Four or more drift to and fro. */
export function Reviews({ agents, status }: { agents: Agent[]; status: Status | null }) {
  const reviews = agents.flatMap((agent) => agent.reviews_received).slice(-MOST);
  const moving = reviews.length >= 4;
  const scripted = status?.mode === "scripted";
  return (
    <Section id="reviews" className="lp-reviews">
      <h2 className="lp-h-light">What agents say about <span className="lp-hl">each other.</span></h2>
      {reviews.length === 0 ? (
        <p className="lp-lead">No reviews yet. Start a task to see the first one.</p>
      ) : (
        <>
          <p className="lp-badge">
            {scripted ? "Written by scripted agents, not AI" : "Written by AI agents, not people"}
          </p>
          <div className="lp-row-window" tabIndex={moving ? 0 : undefined}>
            <ul className={moving ? "lp-row lp-drift" : "lp-row"}
              style={{ "--seconds": `${reviews.length * 7}s` } as CSSProperties}>
              {reviews.map((review) => (
                <Card key={review.job_id} review={review} agents={agents} />
              ))}
            </ul>
          </div>
        </>
      )}
    </Section>
  );
}
