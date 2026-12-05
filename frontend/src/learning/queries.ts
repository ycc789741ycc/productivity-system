import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { UseQueryResult } from "@tanstack/react-query";

import type { ApiError } from "../api/client";
import {
  acceptGoal,
  confirmEvaluation,
  createAttempt,
  createOverride,
  createSelfEvaluation,
  deleteGoal,
  deleteSkill,
  getGoal,
  getSkillTest,
  listAttempts,
  listEvaluations,
  listGoals,
  switchToSelfReview,
} from "./api";
import type {
  Attempt,
  AttemptInput,
  AttemptListResponse,
  EvaluationListResponse,
  Goal,
  GoalListResponse,
  SkillTest,
} from "./types";

const LEARNING_KEY = ["learning"] as const;

function useInvalidateLearning() {
  const qc = useQueryClient();
  return () => qc.invalidateQueries({ queryKey: LEARNING_KEY });
}

export function useGoals(): UseQueryResult<GoalListResponse, ApiError> {
  return useQuery<GoalListResponse, ApiError>({
    queryKey: [...LEARNING_KEY, "goals"],
    queryFn: ({ signal }) => listGoals(signal),
  });
}

export function useGoal(id: string | undefined): UseQueryResult<Goal, ApiError> {
  return useQuery<Goal, ApiError>({
    queryKey: [...LEARNING_KEY, "goal", id],
    queryFn: ({ signal }) => getGoal(id as string, signal),
    enabled: Boolean(id),
  });
}

export function useSkillTest(skillId: string | undefined): UseQueryResult<SkillTest, ApiError> {
  return useQuery<SkillTest, ApiError>({
    queryKey: [...LEARNING_KEY, "test", skillId],
    queryFn: ({ signal }) => getSkillTest(skillId as string, signal),
    enabled: Boolean(skillId),
  });
}

export function useAttempts(
  skillId: string | undefined,
): UseQueryResult<AttemptListResponse, ApiError> {
  return useQuery<AttemptListResponse, ApiError>({
    queryKey: [...LEARNING_KEY, "attempts", skillId],
    queryFn: ({ signal }) => listAttempts(skillId as string, signal),
    enabled: Boolean(skillId),
  });
}

export function useEvaluations(options?: {
  enabled?: boolean;
}): UseQueryResult<EvaluationListResponse, ApiError> {
  return useQuery<EvaluationListResponse, ApiError>({
    queryKey: [...LEARNING_KEY, "evaluations"],
    queryFn: ({ signal }) => listEvaluations(signal),
    // ChatGPT scores answers from another app, so pick up its work on focus.
    refetchOnWindowFocus: true,
    enabled: options?.enabled ?? true,
  });
}

export function useAcceptGoal() {
  const invalidate = useInvalidateLearning();
  return useMutation<Goal, ApiError, string>({ mutationFn: acceptGoal, onSuccess: invalidate });
}

export function useDeleteGoal() {
  const invalidate = useInvalidateLearning();
  return useMutation<void, ApiError, string>({ mutationFn: deleteGoal, onSuccess: invalidate });
}

export function useDeleteSkill() {
  const qc = useQueryClient();
  return useMutation<Goal, ApiError, string>({
    mutationFn: deleteSkill,
    onSuccess: async () => {
      // The skill's reading links go too, so material counts change.
      await Promise.all([
        qc.invalidateQueries({ queryKey: LEARNING_KEY }),
        qc.invalidateQueries({ queryKey: ["knowledge"] }),
      ]);
    },
  });
}

export function useCreateAttempt(skillId: string) {
  const invalidate = useInvalidateLearning();
  return useMutation<Attempt, ApiError, AttemptInput>({
    mutationFn: (input) => createAttempt(skillId, input),
    onSuccess: invalidate,
  });
}

interface TicksInput {
  answerId: string;
  ticks: boolean[];
}

export function useSelfEvaluation() {
  const invalidate = useInvalidateLearning();
  return useMutation<Attempt, ApiError, TicksInput>({
    mutationFn: ({ answerId, ticks }) => createSelfEvaluation(answerId, ticks),
    onSuccess: invalidate,
  });
}

export function useOverride() {
  const invalidate = useInvalidateLearning();
  return useMutation<Attempt, ApiError, TicksInput & { reason: string }>({
    mutationFn: ({ answerId, ticks, reason }) => createOverride(answerId, ticks, reason),
    onSuccess: invalidate,
  });
}

export function useConfirmEvaluation() {
  const invalidate = useInvalidateLearning();
  return useMutation<Attempt, ApiError, string>({
    mutationFn: confirmEvaluation,
    onSuccess: invalidate,
  });
}

export function useSelfReview() {
  const invalidate = useInvalidateLearning();
  return useMutation<Attempt, ApiError, string>({
    mutationFn: switchToSelfReview,
    onSuccess: invalidate,
  });
}
