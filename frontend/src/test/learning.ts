import type { Answer, EvaluationItem, Goal, Skill, SkillTest } from "../learning/types";

export function makeSkill(overrides: Partial<Skill> = {}): Skill {
  return {
    id: "programming",
    title: "Programming",
    description: "Variables, control flow and functions.",
    position: 0,
    prerequisite_ids: [],
    status: "Available",
    choice_question_count: 2,
    open_question_count: 1,
    max_points: 6,
    attempt_count: 0,
    latest_attempt: null,
    best_points: null,
    first_passed_at: null,
    ...overrides,
  };
}

/** The five-skill path from the PoC: Programming passed, Databases awaiting ChatGPT. */
export function makeGoal(overrides: Partial<Goal> = {}): Goal {
  const skills: Skill[] = [
    makeSkill({
      status: "Completed",
      attempt_count: 1,
      best_points: 5,
      first_passed_at: "2026-11-10T09:00:00Z",
      latest_attempt: {
        id: "a1",
        status: "Passed",
        grader: "ChatGPT",
        points: 5,
        max_points: 6,
        created_at: "2026-11-10T09:00:00Z",
        resolved_at: "2026-11-10T10:00:00Z",
      },
    }),
    makeSkill({ id: "backend", title: "Backend", position: 1, prerequisite_ids: ["programming"] }),
    makeSkill({
      id: "databases",
      title: "Databases",
      position: 2,
      prerequisite_ids: ["programming"],
      status: "Awaiting evaluation",
      attempt_count: 1,
      latest_attempt: {
        id: "a2",
        status: "Awaiting evaluation",
        grader: "ChatGPT",
        points: 2,
        max_points: 6,
        created_at: "2026-11-21T09:00:00Z",
        resolved_at: null,
      },
    }),
    makeSkill({
      id: "distributed",
      title: "Distributed Systems",
      position: 3,
      prerequisite_ids: ["backend", "databases"],
      status: "Locked",
    }),
    makeSkill({
      id: "ai",
      title: "AI Engineering",
      position: 4,
      prerequisite_ids: ["databases"],
      status: "Locked",
    }),
  ];
  return {
    id: "g1",
    title: "Software engineering path",
    description: null,
    status: "Active",
    created_at: "2026-11-01T09:00:00Z",
    accepted_at: "2026-11-01T10:00:00Z",
    skill_count: skills.length,
    completed_count: 1,
    awaiting_count: 1,
    available_count: 1,
    skills,
    ...overrides,
  };
}

export function makeTest(overrides: Partial<SkillTest> = {}): SkillTest {
  return {
    learning_skill_id: "backend",
    learning_goal_id: "g1",
    title: "Backend",
    status: "Available",
    max_points: 6,
    questions: [
      {
        id: "q1",
        kind: "Choice",
        prompt: "Which status code fits “not found”?",
        options: ["401", "404", "500"],
        rubric: null,
        citation: null,
      },
      {
        id: "q2",
        kind: "Choice",
        prompt: "Where should a session id live?",
        options: ["localStorage", "HttpOnly cookie"],
        rubric: null,
        citation: null,
      },
      {
        id: "q3",
        kind: "Open",
        prompt: "Design the ticket endpoints.",
        options: null,
        rubric: ["Resources", "Auth", "Ownership", "Errors"],
        citation: null,
      },
    ],
    ...overrides,
  };
}

export function makeAnswer(overrides: Partial<Answer> = {}): Answer {
  return {
    id: "ans1",
    position: 2,
    kind: "Open",
    prompt: "Explain when you would add an index.",
    options: null,
    correct_option_index: null,
    chosen_option_index: null,
    text: "When a frequent query filters on a column.",
    rubric: ["Read pattern", "Write cost", "Storage cost", "EXPLAIN"],
    rubric_ticks: null,
    points: null,
    max_points: 4,
    evaluated_by: null,
    evaluated_at: null,
    chatgpt_ticks: null,
    feedback: null,
    override_reason: null,
    confirmed_at: null,
    citation: null,
    ...overrides,
  };
}

export function makeEvaluation(overrides: Partial<EvaluationItem> = {}): EvaluationItem {
  return {
    state: "pending",
    answer: makeAnswer(),
    skill_attempt_id: "a2",
    grader: "Self",
    learning_skill_id: "databases",
    skill_title: "Databases",
    learning_goal_id: "g1",
    goal_title: "Software engineering path",
    submitted_at: "2026-11-21T09:00:00Z",
    ...overrides,
  };
}
