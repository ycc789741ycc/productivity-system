import type { Citation } from "../knowledge";

// "Draft" only on goals saved before ADR 0013; migration 0022 made them all Active.
export type GoalStatus = "Draft" | "Active";
export type SkillStatus = "Locked" | "Available" | "Awaiting evaluation" | "Completed";
export type AttemptStatus = "Awaiting evaluation" | "Passed" | "Failed";
export type Grader = "Self" | "ChatGPT";
export type QuestionKind = "Choice" | "Open";
export type EvaluationState = "pending" | "scored_by_chatgpt";

export interface AttemptSummary {
  id: string;
  status: AttemptStatus;
  grader: Grader;
  points: number;
  max_points: number;
  created_at: string;
  resolved_at: string | null;
}

export interface Skill {
  id: string;
  title: string;
  description: string | null;
  position: number;
  prerequisite_ids: string[];
  status: SkillStatus;
  choice_question_count: number;
  open_question_count: number;
  max_points: number;
  attempt_count: number;
  latest_attempt: AttemptSummary | null;
  best_points: number | null;
  first_passed_at: string | null;
}

export interface GoalSummary {
  id: string;
  title: string;
  description: string | null;
  status: GoalStatus;
  created_at: string;
  accepted_at: string | null;
  skill_count: number;
  completed_count: number;
  awaiting_count: number;
  available_count: number;
}

export interface Goal extends GoalSummary {
  skills: Skill[];
}

export interface GoalListResponse {
  items: GoalSummary[];
}

export interface Question {
  id: string;
  kind: QuestionKind;
  prompt: string;
  options: string[] | null;
  rubric: string[] | null;
  /** The material this question draws on, snapshotted when it was written. */
  citation: Citation | null;
}

export interface SkillTest {
  learning_skill_id: string;
  learning_goal_id: string;
  title: string;
  status: SkillStatus;
  max_points: number;
  questions: Question[];
}

export interface Answer {
  id: string;
  position: number;
  kind: QuestionKind;
  prompt: string;
  options: string[] | null;
  correct_option_index: number | null;
  chosen_option_index: number | null;
  text: string | null;
  rubric: string[] | null;
  rubric_ticks: boolean[] | null;
  points: number | null;
  max_points: number;
  evaluated_by: Grader | null;
  evaluated_at: string | null;
  chatgpt_ticks: boolean[] | null;
  feedback: string | null;
  override_reason: string | null;
  confirmed_at: string | null;
  citation: Citation | null;
}

export interface Attempt extends AttemptSummary {
  learning_skill_id: string;
  skill_title: string;
  answers: Answer[];
}

export interface AttemptListResponse {
  items: Attempt[];
}

export interface AnswerInput {
  question_id: string;
  chosen_option_index?: number;
  text?: string;
}

export interface AttemptInput {
  grader: Grader;
  answers: AnswerInput[];
}

export interface EvaluationItem {
  state: EvaluationState;
  answer: Answer;
  skill_attempt_id: string;
  grader: Grader;
  learning_skill_id: string;
  skill_title: string;
  learning_goal_id: string;
  goal_title: string;
  submitted_at: string;
}

export interface EvaluationListResponse {
  items: EvaluationItem[];
}
