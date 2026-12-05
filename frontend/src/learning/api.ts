import { apiRequest } from "../api/client";
import type {
  Attempt,
  AttemptInput,
  AttemptListResponse,
  EvaluationListResponse,
  Goal,
  GoalListResponse,
  SkillTest,
} from "./types";

const GOALS = "/api/v1/learning-goals";
const SKILLS = "/api/v1/learning-skills";
const EVALUATIONS = "/api/v1/learning-evaluations";
const ANSWERS = "/api/v1/learning-answers";
const ATTEMPTS = "/api/v1/learning-attempts";

export async function listGoals(signal?: AbortSignal): Promise<GoalListResponse> {
  return apiRequest<GoalListResponse>(GOALS, { signal });
}

export async function getGoal(id: string, signal?: AbortSignal): Promise<Goal> {
  return apiRequest<Goal>(`${GOALS}/${id}`, { signal });
}

export async function acceptGoal(id: string): Promise<Goal> {
  return apiRequest<Goal>(`${GOALS}/${id}/accept`, { method: "POST" });
}

export async function deleteGoal(id: string): Promise<void> {
  return apiRequest<void>(`${GOALS}/${id}`, { method: "DELETE" });
}

/** Removes one skill from its map; returns the map without it. */
export async function deleteSkill(skillId: string): Promise<Goal> {
  return apiRequest<Goal>(`${SKILLS}/${skillId}`, { method: "DELETE" });
}

export async function getSkillTest(skillId: string, signal?: AbortSignal): Promise<SkillTest> {
  return apiRequest<SkillTest>(`${SKILLS}/${skillId}/test`, { signal });
}

export async function listAttempts(
  skillId: string,
  signal?: AbortSignal,
): Promise<AttemptListResponse> {
  return apiRequest<AttemptListResponse>(`${SKILLS}/${skillId}/attempts`, { signal });
}

export async function createAttempt(skillId: string, input: AttemptInput): Promise<Attempt> {
  return apiRequest<Attempt>(`${SKILLS}/${skillId}/attempts`, { method: "POST", body: input });
}

export async function listEvaluations(signal?: AbortSignal): Promise<EvaluationListResponse> {
  return apiRequest<EvaluationListResponse>(EVALUATIONS, { signal });
}

export async function createSelfEvaluation(answerId: string, ticks: boolean[]): Promise<Attempt> {
  return apiRequest<Attempt>(`${ANSWERS}/${answerId}/self-evaluation`, {
    method: "POST",
    body: { rubric_ticks: ticks },
  });
}

export async function createOverride(
  answerId: string,
  ticks: boolean[],
  reason: string,
): Promise<Attempt> {
  return apiRequest<Attempt>(`${ANSWERS}/${answerId}/override`, {
    method: "POST",
    body: { rubric_ticks: ticks, reason },
  });
}

export async function confirmEvaluation(answerId: string): Promise<Attempt> {
  return apiRequest<Attempt>(`${ANSWERS}/${answerId}/confirm`, { method: "POST" });
}

/** Moves an attempt queued for ChatGPT to the user's own review. */
export async function switchToSelfReview(attemptId: string): Promise<Attempt> {
  return apiRequest<Attempt>(`${ATTEMPTS}/${attemptId}/self-review`, { method: "POST" });
}
