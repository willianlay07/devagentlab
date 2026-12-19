import {
  Routes,
  Route,
  Navigate,
} from "react-router";

import AppLayout from "./layouts/AppLayout.jsx";
import ProtectedRoute from "./components/ProtectedRoute.jsx";
import PagePlaceholder from "./components/PagePlaceholder.jsx";

import LoginPage from "./pages/LoginPage.jsx";
import DashboardPage from "./pages/DashboardPage.jsx";
import ProjectsPage from "./pages/ProjectsPage.jsx";
import NewProjectPage from "./pages/NewProjectPage.jsx";
import SetupPage from "./pages/SetupPage.jsx";

export default function App() {
  return (
    <Routes>
      <Route
        path="/"
        element={<Navigate to="/dashboard" replace />}
      />

      <Route path="/login" element={<LoginPage />} />

      <Route element={<ProtectedRoute />}>
        <Route path="/setup" element={<SetupPage />} />

        <Route element={<AppLayout />}>
          <Route
            path="/dashboard"
            element={<DashboardPage />}
          />

          <Route
            path="/projects"
            element={<ProjectsPage />}
          />

          <Route
            path="/projects/new"
            element={<NewProjectPage />}
          />

          <Route
            path="/projects/:projectId"
            element={
              <PagePlaceholder
                title="Project Workspace"
                description="Autonomous agent execution and secure live website preview will be implemented in Step 3.11."
                linkTo="/projects"
                linkLabel="My Projects"
              />
            }
          />
        </Route>
      </Route>

      <Route
        path="*"
        element={<Navigate to="/dashboard" replace />}
      />
    </Routes>
  );
}