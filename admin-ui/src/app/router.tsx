import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import {
  createBrowserRouter,
  Navigate,
  RouterProvider,
  useLocation
} from "react-router-dom";
import { getCurrentUser } from "../api/auth";
import { ApiError } from "../api/client";
import type { CurrentAdminUser, Permission } from "../api/types";
import { AppShell } from "../components/AppShell";
import { AuthContext } from "./auth";
import { DashboardPage } from "../pages/DashboardPage";
import {
  AiAssessmentsPage,
  CandidatesPage,
  EmailDeliveriesPage,
  PushDecisionsPage
} from "../pages/event-flow/EventFlowPage";
import {
  AdminUsersPage,
  RecipientsPage,
  SourcesPage,
  WatchlistPage
} from "../pages/configuration/ConfigurationPages";
import { LoginPage } from "../pages/LoginPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";
import { DeadLettersPage, PipelineTracesPage } from "../pages/recovery/RecoveryPages";
import { AuditLogsPage } from "../pages/security/AuditLogsPage";

export function useOptionalCurrentUser() {
  return useQuery({
    queryKey: ["auth", "me"],
    queryFn: getCurrentUser,
    retry: false
  });
}

function ProtectedRoute({ children }: { children: ReactNode }) {
  const location = useLocation();
  const currentUser = useOptionalCurrentUser();

  if (currentUser.isPending) {
    return <div className="screen-state">正在校验登录状态</div>;
  }

  if (currentUser.error instanceof ApiError && currentUser.error.status === 401) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  if (currentUser.error instanceof ApiError && currentUser.error.status === 403) {
    return <div className="screen-state screen-state--error">权限不足，无法访问后台。</div>;
  }

  if (currentUser.isError || !currentUser.data) {
    return <Navigate to="/login" replace state={{ from: location }} />;
  }

  const user = currentUser.data as CurrentAdminUser;
  const permissions = new Set(user.permissions);

  return (
    <AuthContext.Provider
      value={{
        user,
        hasPermission: (permission: Permission) => permissions.has(permission)
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

const placeholderRoutes = [
  ["failures", "最近失败", "集中查看最近失败的 pipeline trace、dead letter 和邮件失败记录。"],
] as const;

export const router = createBrowserRouter(
  [
    {
      path: "/login",
      element: <LoginPage />
    },
    {
      path: "/",
      element: (
        <ProtectedRoute>
          <AppShell />
        </ProtectedRoute>
      ),
      children: [
        { index: true, element: <DashboardPage /> },
        { path: "candidates", element: <CandidatesPage /> },
        { path: "ai-assessments", element: <AiAssessmentsPage /> },
        { path: "push-decisions", element: <PushDecisionsPage /> },
        { path: "email-deliveries", element: <EmailDeliveriesPage /> },
        { path: "pipeline-traces", element: <PipelineTracesPage /> },
        { path: "dead-letters", element: <DeadLettersPage /> },
        { path: "watchlist", element: <WatchlistPage /> },
        { path: "sources", element: <SourcesPage /> },
        { path: "recipients", element: <RecipientsPage /> },
        { path: "admin-users", element: <AdminUsersPage /> },
        { path: "audit-logs", element: <AuditLogsPage /> },
        ...placeholderRoutes.map(([path, title, description]) => ({
          path,
          element: <PlaceholderPage title={title} description={description} />
        }))
      ]
    }
  ],
  {
    basename: "/admin"
  }
);

export function AppRouter() {
  return <RouterProvider router={router} />;
}
