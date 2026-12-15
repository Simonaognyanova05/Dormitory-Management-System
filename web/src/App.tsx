import { Center, Loader } from "@mantine/core";
import type { ReactNode } from "react";
import { Navigate, Route, Routes } from "react-router-dom";

import type { Role } from "./api/types";
import { useAuth } from "./auth/AuthContext";
import { Layout } from "./components/Layout";
import { AdminDashboardPage } from "./pages/AdminDashboardPage";
import { AdminApplicationDetailPage } from "./pages/AdminApplicationDetailPage";
import { AdminApplicationsPage } from "./pages/AdminApplicationsPage";
import { AdminDormitoriesPage } from "./pages/AdminDormitoriesPage";
import { AdminDormitoryDetailPage } from "./pages/AdminDormitoryDetailPage";
import { LoginPage, RegisterPage } from "./pages/AuthPages";
import { MyApplicationPage } from "./pages/MyApplicationPage";
import { AdminReportsPage } from "./pages/AdminReportsPage";
import { NotificationsPage } from "./pages/NotificationsPage";

function homeFor(role: Role) {
  return role === "admin" ? "/admin/dashboard" : "/application";
}

/** Shows the page only to logged-in users, and only to the given role if one is set. */
function RequireUser({ role, children }: { role?: Role; children: ReactNode }) {
  const { user } = useAuth();
  if (!user) return <Navigate to="/login" replace />;
  if (role && user.role !== role) return <Navigate to={homeFor(user.role)} replace />;
  return children;
}

/** Login and register are only for visitors; a logged-in user goes to their home page. */
function GuestOnly({ children }: { children: ReactNode }) {
  const { user } = useAuth();
  return user ? <Navigate to={homeFor(user.role)} replace /> : children;
}

export function App() {
  const { user } = useAuth();

  if (user === undefined) {
    return (
      <Center mih="100vh">
        <Loader />
      </Center>
    );
  }

  return (
    <Routes>
      <Route path="/login" element={<GuestOnly><LoginPage /></GuestOnly>} />
      <Route path="/register" element={<GuestOnly><RegisterPage /></GuestOnly>} />

      <Route element={<RequireUser><Layout /></RequireUser>}>
        <Route path="/application" element={<RequireUser role="student"><MyApplicationPage /></RequireUser>} />
        <Route path="/notifications" element={<RequireUser role="student"><NotificationsPage /></RequireUser>} />

        <Route path="/admin/dashboard" element={<RequireUser role="admin"><AdminDashboardPage /></RequireUser>} />
        <Route path="/admin/applications"
          element={<RequireUser role="admin"><AdminApplicationsPage /></RequireUser>} />
        <Route path="/admin/applications/:id"
          element={<RequireUser role="admin"><AdminApplicationDetailPage /></RequireUser>} />
        <Route path="/admin/dormitories"
          element={<RequireUser role="admin"><AdminDormitoriesPage /></RequireUser>} />
        <Route path="/admin/dormitories/:id"
          element={<RequireUser role="admin"><AdminDormitoryDetailPage /></RequireUser>} />
        <Route path="/admin/reports"
          element={<RequireUser role="admin"><AdminReportsPage /></RequireUser>} />
      </Route>

      <Route path="*" element={<Navigate to={user ? homeFor(user.role) : "/login"} replace />} />
    </Routes>
  );
}
