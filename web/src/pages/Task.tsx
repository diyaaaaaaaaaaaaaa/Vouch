import { ReactNode, useEffect, useRef, useState } from "react";
import type { PageProps } from "../App";
import { enterAsOperator, get, post } from "../api";
import { Bars } from "../components/Bars";
import { AgentStatus, Empty, Name, NeedControl, Status } from "../components/common";
import type { Agent, Citation, Entry, LogLine, Step, Story, Task, TaskRow } from "../types";
import { LAST, navHeight, useFollow } from "../useFollow";
import { usePoll } from "../usePoll";
import { askedToWatch, forgetWatch } from "../watch";
import { MODES, one, OUTCOMES, signed, SKILLS, settingWords } from "../words";

const CHAPTERS = ["Problem", "Hiring", "Challenge", "Proof", "Trust", "Decision"];
const ENDED = ["approved", "rejected"];
const STATES: Record<string, string> = {
  triage: "building the timeline", planning: "hiring", working: "investigating",
  reporting: "writing the report", approval: "waiting for your decision",
  approved: "approved", rejected: "rejected", needs_person: "needs a person", cancelled: "cancelled",
};
const words = (state: string) => STATES[state] ?? state;
const WORKING = ["triage", "planning", "working", "reporting"];

/* A visitor's own jump to a section, from a step box or the decision link. */
function jump(number: number) {
  const section = document.getElementById(`step-${number}`);
  section?.scrollIntoView?.();
  section?.focus({ preventScroll: true });
}

const ofSkill = (task: Task, skill: string) => task.steps.filter((s) => s.skill === skill);
const outputOf = (step: Step) => step.signed_output?.body.output;
const judged = (step: Step) => step.check_outcome !== null;

/* Which of the six chapters is happening now (0 is the first). */
export function chapterNow(task: Task): number {
  if (ENDED.includes(task.state)) return 6;
  if (task.state === "reporting" || task.state === "approval") return 5;
  if (ofSkill(task, "fix-verification").some(judged)) return 3;
  if (ofSkill(task, "root-cause").some((s) => outputOf(s))) return 2;
  return 1;
}

export function TaskPage({ status, agents, operator, refresh }: PageProps) {
  const rows = usePoll(() => get<{ tasks: TaskRow[] }>("/tasks"), "tasks");
  const [picked, setPicked] = useState("");
  const [problem, setProblem] = useState("");
  const [wanted, setWanted] = useState(false); // a first visitor asked for a task
  const mine = (rows.data?.tasks ?? []).filter((t) => !t.probation);
  const id = picked || mine[mine.length - 1]?.task_id || "";

  const act = async (action: () => Promise<unknown>) => {
    try {
      await action();
      setProblem("");
    } catch (error) {
      setProblem((error as Error).message);
    }
  };
  const ready = agents.some((a) => !a.paused_by && a.status === "active"
    && a.skills["log-triage"] && !a.skills["log-triage"].on_probation);
  const started = useRef(""); // the task this visit started, which is worth following
  const start = () => act(async () => {
    const made = await post<{ task_id: string }>("/tasks", {});
    started.current = made.task_id;
    setPicked(made.task_id);
  });
  // One press: enter now, and start the first task as soon as an agent can lead it.
  const enter = () => act(async () => {
    await enterAsOperator();
    setWanted(mine.length === 0);
    refresh();
  });
  useEffect(() => {
    if (wanted && ready && operator) {
      setWanted(false);
      start();
    }
  }, [wanted, ready, operator]);
  // Arriving from the landing page's button is the same one press.
  const [asked, setAsked] = useState(askedToWatch);
  useEffect(forgetWatch, []);
  useEffect(() => {
    if (!asked || !rows.data || !status) return;
    setAsked(false);
    if (mine.length > 0 || !status.demo || status.view) return;
    if (operator) setWanted(true);
    else enter();
  }, [asked, rows.data, status]);

  return (
    <>
      <div className="head">
        <h1>AI agents check <span className="hl">each other's work.</span></h1>
        <p className="lead">
          A shop's checkout breaks. AI agents find each other, investigate, and argue.
          Code tests their answer. A person has the last word.
        </p>
        <div className="row">
          {operator ? (
            <button className="btn primary big" onClick={start} disabled={status?.stop_all || !ready}>
              Start a checkout task
            </button>
          ) : status?.demo && rows.data ? (
            <button className="btn primary big" onClick={enter}>
              {mine.length === 0 ? "Watch AI agents solve a problem" : "Take control"}
            </button>
          ) : (
            !status?.demo && <span className="muted">This is a read-only view.</span>
          )}
          {mine.length > 1 && (
            <label className="small">
              Task{" "}
              <select className="btn" value={id} onChange={(e) => setPicked(e.target.value)}>
                {mine.map((t, index) => (
                  <option key={t.task_id} value={t.task_id}>
                    {index + 1}. {words(t.state)}
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {status?.stop_all && (
          <p className="needs-you">{operator ? "Everything is stopped. Press Resume all to continue." : "Everything is stopped."}</p>
        )}
        {operator && !status?.stop_all && !ready && (
          <p className="muted small">
            No lead is ready yet. New agents first pass three small probation tasks (a few seconds).
            If the lead is paused, resume it on the Network page.
          </p>
        )}
        {problem && <div className="banner bad" role="alert">{problem}</div>}
      </div>
      {!rows.data && !rows.down && <p className="muted">Loading…</p>}
      {rows.data && !id && (
        <Empty title="No task yet">
          {wanted
            ? "Your task starts as soon as the agents have their first scores."
            : !operator
            ? "Press the button above to watch the agents work."
            : ready
            ? "Start a checkout task to watch the agents work."
            : "The agents are still earning their first scores. This takes a few seconds; see the Network page."}
        </Empty>
      )}
      {id && (
        <OneTask key={id} id={id} status={status} agents={agents} operator={operator}
          refresh={refresh} act={act} start={start} startedHere={started.current === id} />
      )}
    </>
  );
}

type OneTaskProps = PageProps & {
  id: string; act: (action: () => Promise<unknown>) => void; start: () => void; startedHere: boolean;
};

function OneTask(props: OneTaskProps) {
  const { data: task } = usePoll(() => get<Task>(`/tasks/${props.id}`), `task ${props.id}`);
  const { data: story } = usePoll(() => get<Story>(`/tasks/${props.id}/story`), `story ${props.id}`);
  if (!task || !story) return <p className="muted">Loading the task…</p>;
  return <TaskView {...props} task={task} story={story} />;
}

/* The step names under the navbar while the page follows along. */
function FollowBar({ follow, replay }: { follow: ReturnType<typeof useFollow>; replay: boolean }) {
  return (
    <div className={follow.at === LAST ? "followbar arrived" : "followbar"} style={{ top: navHeight() }}>
      <ol aria-label="Following">
        {CHAPTERS.map((title, index) => (
          <li key={title} aria-current={index === follow.at ? "step" : undefined}>{title}</li>
        ))}
      </ol>
      <div className="row">
        {follow.following
          ? <span className="small">{replay ? "Following the recording" : "Following live"}</span>
          : <button className="btn" onClick={follow.again}>Follow again</button>}
        {!follow.everything && <button className="btn" onClick={follow.showAll}>Show everything</button>}
      </div>
    </div>
  );
}

function TaskView({ status, agents, operator, act, start, startedHere, task, story }: OneTaskProps & {
  task: Task; story: Story;
}) {
  const stuck = task.state === "needs_person";
  const ended = ENDED.includes(task.state);
  const follow = useFollow(task, startedHere || WORKING.includes(task.state),
    stuck || !!status?.stop_all);
  const now = !ended && (follow.following || follow.behind) ? follow.at : chapterNow(task);
  const showBar = follow.on && !ended && !stuck && !(follow.everything && follow.at === LAST);
  const shows = (stage: number) => stage <= follow.visible;

  return (
    // Room below lets the newest stage rise to the top. It stays when the visitor takes over,
    // so the page never shrinks under them.
    <div className={showBar ? "task following" : "task"}>
      {showBar && <FollowBar follow={follow} replay={task.mode === "replay"} />}
      <p className="sr-only" aria-live="polite">
        {follow.on && `Step ${follow.at + 1} of 6: ${CHAPTERS[follow.at]}`}
      </p>
      <ol className="progress" aria-label="Progress">
        {CHAPTERS.map((title, index) => (
          <li key={title} className={index < now ? "done" : index === now && !stuck ? "now" : ""}>
            <button onClick={() => { follow.stop(); jump(index + 1); }}>
              <b>{index < now ? "✔" : index + 1}</b>{title}
            </button>
          </li>
        ))}
      </ol>
      <div className="row">
        <Status tone="info">{MODES[task.mode ?? ""] ?? "mode not recorded"}</Status>
        {!follow.behind && <Status tone={stuck ? "bad" : "plain"}>{words(task.state)}</Status>}
        {/* In the chips' row, so that appearing adds no height and moves nothing. */}
        <span role="status">
          {task.state === "approval" && operator && !follow.following && !follow.behind && (
            // The address names the page, so the jump must not change it.
            <a href="#/task" onClick={(e) => { e.preventDefault(); jump(6); }}>
              Your decision is needed. Go to step 6 ↓
            </a>
          )}
        </span>
      </div>
      {task.reused && <div className="banner calm">{task.reused}</div>}
      {stuck && (
        <div className="banner needs-you" role="alert">
          <p><strong>This task needs a person.</strong> {task.note}</p>
          {!operator && <NeedControl demo={status?.demo} to="carry on" />}
          {operator && (
            <div className="row">
              <button className="btn primary" onClick={start}>Start a new task</button>
              <button className="btn" onClick={() => act(() => post(`/tasks/${task.task_id}/continue`))}>
                Try this one again
              </button>
            </div>
          )}
        </div>
      )}
      <Problem story={story} />
      {shows(1) && <Hiring task={task} agents={agents} />}
      {shows(2) && <Challenge task={task} story={story} agents={agents} />}
      {shows(3) && <Proof task={task} story={story} agents={agents} />}
      {shows(4) && <Trust task={task} story={story} agents={agents} stopped={status?.stop_all} />}
      {shows(5) && <Decision task={task} operator={operator} demo={status?.demo} act={act} />}
    </div>
  );
}

function Chapter({ number, title, say, children }: {
  number: number; title: string; say: string; children: ReactNode;
}) {
  return (
    <section className="chapter card" id={`step-${number}`} tabIndex={-1}>
      <header>
        <span className="number">{number}</span>
        <div>
          <h2>{title}</h2>
          <p className="muted">{say}</p>
        </div>
      </header>
      {children}
    </section>
  );
}

function Problem({ story }: { story: Story }) {
  return (
    <Chapter number={1} title="A problem arrives" say={story.title}>
      <div className="cols">
        <p className="lead">“{story.report}”</p>
        <div>
          <div className="figure">{one(story.error_before)}%</div>
          <p className="muted">of checkouts fail right now (simulated)</p>
        </div>
      </div>
    </Chapter>
  );
}

const GONE: Record<string, string> = {
  released: "had the job taken away", declined: "did not take the job", failed: "failed the job",
};

function Hiring({ task, agents }: { task: Task; agents: Agent[] }) {
  const dropped = task.steps.filter((s) => GONE[s.state]);
  return (
    <Chapter number={2} title="AI agents hire each other"
      say="The network picks a lead. The lead chooses its partners and says why.">
      {task.choices.length === 0 && <p className="muted">Waiting for the first hire.</p>}
      {task.choices.length > 0 && (
        <p className="small">
          Ranking points combine trust score (70%), recent passes (20%) and availability (10%), so
          they differ from the trust score.
        </p>
      )}
      {task.choices.some((c) => c.reason.includes("may_choose")) && (
        <p className="small">
          “may_choose” means its ranking is close enough to the best to be hired.
        </p>
      )}
      <div className="cols">
        {task.choices.map((choice, index) => (
          <div className="inner stack" key={index}>
            <p>
              {choice.skill === "log-triage"
                ? "The network picked " : <><Name agents={agents} id={task.lead_id} /> hired </>}
              <Name agents={agents} id={choice.chosen_id} />
            </p>
            <p className="small muted">{SKILLS[choice.skill]}. Reason given: “{choice.reason}”</p>
            <Bars choice={choice} />
            {!choice.top_choice && <Status tone="warn">Not the top-ranked agent</Status>}
          </div>
        ))}
      </div>
      {dropped.map((step) => (
        <p key={step.step_id} className="banner">
          <Name agents={agents} id={step.agent_id} /> {GONE[step.state]} ({SKILLS[step.skill]}).
        </p>
      ))}
    </Chapter>
  );
}

function Quotes({ items, logs }: { items: Citation[]; logs: LogLine[] }) {
  return (
    <ul className="stack">
      {items.map((item, index) => {
        const line = logs.find((l) => l.id === item.line_id);
        const at = line ? line.message.indexOf(item.quote) : -1;
        return (
          <li className="quote" key={index}>
            <blockquote>“{item.quote}”</blockquote>
            <div className="logline">
              <span className="muted">Log line {item.line_id}: </span>
              {!line ? "no such line" : at < 0 ? line.message : (
                <>
                  {line.message.slice(0, at)}<mark>{item.quote}</mark>
                  {line.message.slice(at + item.quote.length)}
                </>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

function Challenge({ task, story, agents }: { task: Task; story: Story; agents: Agent[] }) {
  const causes = ofSkill(task, "root-cause").filter((s) => outputOf(s));
  const verifiers = ofSkill(task, "fix-verification").filter((s) => outputOf(s));
  const objections = story.events.filter((e: Entry) => e.action === "revision");
  const explained = causes.findIndex((s) => outputOf(s)!.cause_setting === "db_pool_size");
  return (
    <Chapter number={3} title="One agent challenges another"
      say="One names the cause and quotes the logs. A different owner's agent tries to disprove it.">
      {causes.length === 0 && <p className="muted">Waiting for a cause to be named.</p>}
      {causes.map((step, index) => (
        <div className="panel stack" key={step.step_id}>
          <p>
            <Name agents={agents} id={step.agent_id} /> says the cause is the setting{" "}
            <mark>{outputOf(step)!.cause_setting}</mark>
          </p>
          {index === explained && (
            <p className="small">
              This setting limits how many database connections the shop can use at once.
            </p>
          )}
          <Quotes items={outputOf(step)!.evidence ?? []} logs={story.logs} />
        </div>
      ))}
      {objections.map((entry) => (
        <p className="banner bad" key={entry.index}>
          <strong>Objection.</strong> The verifier disagreed with{" "}
          {entry.details.claim?.cause_setting ?? "the first answer"}. The finder may revise once.
        </p>
      ))}
      {verifiers.map((step) => {
        const output = outputOf(step)!;
        return (
          <div className="inner" key={step.step_id}>
            <Name agents={agents} id={step.agent_id} />{" "}
            {output.verdict === "disagree"
              ? "tried to disprove the cause and disagrees."
              : <>tried to disprove the cause, could not, and proposes <mark>
                  {settingWords(output.fix ?? {})}</mark></>}
          </div>
        );
      })}
    </Chapter>
  );
}

function Proof({ task, story, agents }: { task: Task; story: Story; agents: Agent[] }) {
  const checked = task.steps.filter(judged);
  const restoring = Object.entries(story.restoring);
  return (
    <Chapter number={4} title="Code proves the answer"
      say="No AI marks the work. The network runs the fix in a simulation and checks every quote.">
      {story.error_after !== null && (
        <div>
          <div className="figure">
            {one(story.error_before)}% → <span className="hl">{one(story.error_after)}%</span>
          </div>
          <p className="muted">failing checkouts before and after the fix (simulated)</p>
        </div>
      )}
      {restoring.map(([cause, rate]) => (
        <p key={cause}>
          Putting back only <mark>{cause}</mark> would leave <strong>{one(rate)}%</strong> failing.
        </p>
      ))}
      {checked.length === 0 && <p className="muted">Nothing has been checked yet.</p>}
      <ul className="stack">
        {checked.map((step) => (
          <li key={step.step_id} className="row">
            <Status tone={step.check_outcome === "passed" ? "good" : "bad"}>
              {OUTCOMES[step.check_outcome!]}
            </Status>
            <span><Name agents={agents} id={step.agent_id} />: {step.check_reason}</span>
          </li>
        ))}
      </ul>
    </Chapter>
  );
}

/* One checked job: the score now, as on the Network page, and how this task moved it. */
type Scores = { task: Task; agents: Agent[] };

function TrustCard({ entry, task, agents, fresh, stopped }: {
  entry: Entry; task: Task; agents: Agent[]; fresh: boolean; stopped?: boolean;
}) {
  const d = entry.details;
  const agent = agents.find((a) => a.profile.agent_id === d.agent_id);
  const review = task.reviews.find((r) => r.job_id === d.step_id);
  const points = task.review_points?.[d.step_id] ?? 0;
  const now = agent?.skills[d.job[2]]?.score ?? d.score_after + points;
  const why = !d.counted ? "for repeat work, which earns no credit"
    : d.outcome === "passed" ? "for passing the check"
      : `for ${OUTCOMES[d.outcome].toLowerCase()}`;
  return (
    <div className="inner stack">
      <div className="row between">
        <span><Name agents={agents} id={d.agent_id} /></span>
        {agent && <AgentStatus status={agent.status} stopped={stopped} />}
      </div>
      {fresh ? <div className="figure">{one(now)}</div> : <p className="lead muted">Updating…</p>}
      <p className="small">
        {one(d.score_before)} → {one(d.score_after)} {why}
        {review && `, ${signed(points)} from the lead's review`}.
        {fresh && one(now) !== one(d.score_after + points) && " Later work has changed it since."}
      </p>
    </div>
  );
}

function Trust({ task, story, agents, stopped }: {
  task: Task; story: Story; agents: Agent[]; stopped?: boolean;
}) {
  const checks = story.events.filter((e) => e.action === "check");
  // The page's other polls can lag behind a check, so scores are asked for again after each
  // new check or review, together with the task they are compared with.
  const { data: fresh } = usePoll<Scores>(async () => {
    const [now, list] = await Promise.all([
      get<Task>(`/tasks/${task.task_id}`), get<{ agents: Agent[] }>("/agents"),
    ]);
    return { task: now, agents: list.agents };
  }, `trust ${task.task_id} ${checks.length} ${task.reviews.length}`);
  return (
    <Chapter number={5} title="Trust changes"
      say="Passing raises a score. Wrong work lowers it. Repeating a solved problem earns nothing.">
      {checks.length === 0 && <p className="muted">Scores change once the work is checked.</p>}
      <div className="cards">
        {checks.map((entry) => (
          <TrustCard key={entry.index} entry={entry} task={fresh?.task ?? task}
            agents={fresh?.agents ?? agents} fresh={!!fresh} stopped={stopped} />
        ))}
      </div>
      {task.reviews.map((review) => (
        <p key={review.job_id} className="small">
          The lead's review of <Name agents={agents} id={review.reviewee_id} />:{" "}
          {review.value > 0 ? "+" : ""}{review.value} out of 100, “{review.reason}” (the lead's opinion)
        </p>
      ))}
    </Chapter>
  );
}

function Decision({ task, operator, demo, act }: {
  task: Task; operator: boolean; demo?: boolean; act: (action: () => Promise<unknown>) => void;
}) {
  const passed = task.steps.filter((s) => s.check_outcome === "passed");
  const decide = (word: string) => act(() => post(`/tasks/${task.task_id}/${word}`));
  return (
    <Chapter number={6} title="A person decides"
      say="The report is the lead's own words. The facts beside it are the network's.">
      {!task.report ? <p className="muted">The report comes once the work has been checked.</p> : (
        <div className="cols">
          <div className="panel stack">
            <Status tone="warn">
              Written by {task.mode === "scripted" ? "a script" : "AI"}, not checked
            </Status>
            <p className="small">Compare it with the checked facts before you decide.</p>
            <p>{task.report.text}</p>
          </div>
          <div className="panel stack">
            <Status tone="good">Checked by code</Status>
            <ul>{passed.map((s) => <li key={s.step_id}>✔ {s.check_reason}</li>)}</ul>
          </div>
        </div>
      )}
      {task.state === "approval" && operator && (
        <div className="row">
          <button className="btn primary big" onClick={() => decide("approve")}>Approve</button>
          <button className="btn stop big" onClick={() => decide("reject")}>Reject</button>
        </div>
      )}
      {task.state === "approval" && !operator && (
        <NeedControl demo={demo} to="approve or reject" />
      )}
      {ENDED.includes(task.state) && (
        <>
          <Status tone={task.state === "approved" ? "good" : "bad"}>A person {task.state} this report</Status>
          <p>That’s the whole job: found, checked and decided.</p>
          <div className="row">
            <a className="btn primary big" href="#/attacks">Try to cheat it →</a>
            <a className="btn big" href="#/network">See the agents’ scores</a>
          </div>
        </>
      )}
    </Chapter>
  );
}
