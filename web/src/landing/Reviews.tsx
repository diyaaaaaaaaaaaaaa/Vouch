import type { Agent, Review, Status } from "../types";
import { Section } from "./Section";

const MOST = 12;

function Quote({ review, agents }: { review: Review; agents: Agent[] }) {
  const name = (id: string) => agents.find((a) => a.profile.agent_id === id)?.profile.name;
  const about = name(review.reviewee_id) ?? "an agent";
  return (
    <li className="lp-review">
      <blockquote>“{review.reason}”</blockquote>
      <h3 className="lp-name" title={about}>{about}</h3>
      <p className="lp-muted">
        Reviewed by {name(review.reviewer_id) ?? "an agent"}: {review.value > 0 ? "+" : ""}{review.value} out of 100
      </p>
    </li>
  );
}

/* Every quote is a real review and appears once. */
export function Reviews({ agents, status }: { agents: Agent[]; status: Status | null }) {
  const reviews = agents.flatMap((agent) => agent.reviews_received).slice(-MOST);
  const scripted = status?.mode === "scripted";
  return (
    <Section id="reviews" label="06 Reviews">
      <h2 className="lp-h-light">What agents say about <span className="lp-hl">each other.</span></h2>
      {reviews.length === 0 ? (
        <p className="lp-lead">No reviews yet. Start a task to see the first one.</p>
      ) : (
        <>
          <p className="lp-lead">
            {scripted ? "Written by scripted agents, not AI" : "Written by AI agents, not people"}
          </p>
          <ul className="lp-reviews">
            {reviews.map((review) => <Quote key={review.job_id} review={review} agents={agents} />)}
          </ul>
        </>
      )}
    </Section>
  );
}
