import { Link } from "react-router";
import {
  FolderOpen,
  CircleCheck,
  FileText,
  CircleAlert,
  Plus,
} from "lucide-react";

import useProjects from "../hooks/useProjects.js";
import ProjectList from "../components/ProjectList.jsx";

export default function DashboardPage() {
  const {
    projects,
    loading,
    error,
    refresh,
  } = useProjects();

  const stats = [
    {
      label: "Total Projects",
      value: projects.length,
      icon: FolderOpen,
      color: "text-app-primary",
    },
    {
      label: "Ready",
      value: projects.filter(
        (project) => project.status === "ready"
      ).length,
      icon: CircleCheck,
      color: "text-app-success",
    },
    {
      label: "Drafts",
      value: projects.filter(
        (project) => project.status === "draft"
      ).length,
      icon: FileText,
      color: "text-app-muted",
    },
    {
      label: "Needs Review",
      value: projects.filter(
        (project) => project.status === "needs_review"
      ).length,
      icon: CircleAlert,
      color: "text-app-warning",
    },
  ];

  return (
    <div className="space-y-8">
      <section className="rounded-2xl border border-app-border bg-app-surface p-6 sm:p-8">
        <h2 className="text-2xl font-semibold sm:text-3xl">
          Build your next website.
        </h2>

        <p className="mt-3 max-w-lg text-app-muted">
          Create and manage responsive website projects
          with your autonomous AI coding agent.
        </p>

        <Link
          to="/projects/new"
          className="mt-6 inline-flex items-center gap-2 rounded-lg bg-app-primary px-4 py-3 font-medium text-white hover:bg-app-primary-hover"
        >
          <Plus className="size-5" />
          New Project
        </Link>
      </section>

      {loading && (
        <p role="status" className="text-app-muted">
          Loading dashboard...
        </p>
      )}

      {error && (
        <div className="space-y-3">
          <p role="alert" className="text-app-danger">
            {error}
          </p>

          <button
            onClick={refresh}
            className="rounded-lg border border-app-border px-4 py-2"
          >
            Retry
          </button>
        </div>
      )}

      {!loading && !error && (
        <>
          <section className="grid grid-cols-2 gap-3 lg:grid-cols-4">
            {stats.map((stat) => {
              const Icon = stat.icon;

              return (
                <div
                  key={stat.label}
                  className="rounded-xl border border-app-border bg-app-surface p-4"
                >
                  <div className="flex items-center justify-between gap-2">
                    <p className="text-xs text-app-muted sm:text-sm">
                      {stat.label}
                    </p>

                    <Icon
                      className={`size-5 shrink-0 ${stat.color}`}
                    />
                  </div>

                  <p className="mt-3 text-2xl font-semibold sm:text-3xl">
                    {stat.value}
                  </p>
                </div>
              );
            })}
          </section>

          <section>
            <div className="mb-4 flex items-center justify-between gap-3">
              <h2 className="text-lg font-semibold">
                Recent Projects
              </h2>

              <Link
                to="/projects"
                className="text-sm text-app-primary"
              >
                View All
              </Link>
            </div>

            <ProjectList projects={projects.slice(0, 5)} />
          </section>
        </>
      )}
    </div>
  );
}