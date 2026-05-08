import { Navigate, type RouteObject } from "react-router-dom";

import { AppShell } from "./AppShell";
import { LoginPage, ProtectedRoute, RegisterPage } from "./auth";
import { NewsPage } from "./news";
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
          { path: "news", element: <NewsPage /> },
        ],
      },
      { path: "*", element: <Navigate to="/tickets" replace /> },
    ],
  },
];
