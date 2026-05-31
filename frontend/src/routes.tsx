import { Navigate, type RouteObject } from "react-router-dom";

import { AppShell } from "./AppShell";
import { LoginPage, ProtectedRoute, RegisterPage } from "./auth";
import { FlashcardListPage, FlashcardReviewPage, FlashcardStatsPage } from "./flashcards";
import { NewsDetailPage, NewsDigestPage, NewsListPage } from "./news";
import { SettingsPage } from "./settings";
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
          { path: "tickets", element: <TicketListPage /> },
          { path: "tickets/:id", element: <TicketDetailPage /> },
          { path: "news", element: <NewsListPage /> },
          { path: "news/digest", element: <NewsDigestPage /> },
          { path: "news/:id", element: <NewsDetailPage /> },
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
