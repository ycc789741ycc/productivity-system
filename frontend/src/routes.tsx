import { Navigate, type RouteObject } from "react-router-dom";

import { AppShell } from "./AppShell";
import { LoginPage, ProtectedRoute, RegisterPage } from "./auth";
import { FlashcardListPage, FlashcardReviewPage, FlashcardStatsPage } from "./flashcards";
import { KnowledgePage, MaterialPage, NewMaterialPage } from "./knowledge";
import { EvaluatePage, GoalPage, GoalsPage, SkillTestPage } from "./learning";
import { ProgressPage } from "./progress";
import { SettingsPage } from "./settings";
import { BacklogPage, ProposalPage, SprintPage } from "./sprints";
import { TicketDetailPage, TicketListPage } from "./tickets";

export const routes: RouteObject[] = [
  {
    element: <AppShell />,
    children: [
      { index: true, element: <Navigate to="/tickets" replace /> },
      { path: "login", element: <LoginPage /> },
      { path: "register", element: <RegisterPage /> },
      {
        element: <ProtectedRoute />,
        children: [
          // Static segments outrank `:id`, so these never shadow a ticket id.
          { path: "tickets", element: <TicketListPage view="board" /> },
          { path: "tickets/timeline", element: <TicketListPage view="timeline" /> },
          { path: "tickets/archive", element: <TicketListPage view="archive" /> },
          { path: "tickets/:id", element: <TicketDetailPage /> },
          { path: "backlog", element: <BacklogPage /> },
          { path: "backlog/proposal", element: <ProposalPage /> },
          { path: "sprint", element: <SprintPage /> },
          { path: "progress", element: <ProgressPage /> },
          { path: "learn", element: <GoalsPage /> },
          { path: "learn/goals/:id", element: <GoalPage /> },
          { path: "learn/skills/:id/test", element: <SkillTestPage /> },
          { path: "learn/evaluate", element: <EvaluatePage /> },
          { path: "knowledge", element: <KnowledgePage /> },
          { path: "knowledge/new", element: <NewMaterialPage /> },
          { path: "knowledge/:id", element: <MaterialPage /> },
          { path: "flashcards", element: <FlashcardListPage /> },
          { path: "flashcards/review", element: <FlashcardReviewPage /> },
          { path: "flashcards/stats", element: <FlashcardStatsPage /> },
          { path: "settings", element: <SettingsPage /> },
        ],
      },
      { path: "*", element: <Navigate to="/tickets" replace /> },
    ],
  },
];
