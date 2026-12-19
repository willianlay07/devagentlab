import { useState } from "react";
import { Link } from "react-router";
import { Plus, Search } from "lucide-react";

import { ApiError } from "../api/client.js";
import {
  renameProject,
  archiveProject,
} from "../api/projects.js";

import useProjects from "../hooks/useProjects.js";
import ProjectList from "../components/ProjectList.jsx";

export default function ProjectsPage() {
  const {
    projects,
    loading,
    error,
    refresh,
  } = useProjects();

  const [search, setSearch] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const filteredProjects = projects.filter((project) =>
    project.name
      .toLowerCase()
      .includes(search.trim().toLowerCase())
  );

  async function handleRename(projectId, name) {
    setBusy(true);
    setActionError("");

    try {
      await renameProject(projectId, name);
      refresh();
      return true;
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Unable to rename project."
      );

      return false;
    } finally {
      setBusy(false);
    }
  }

  async function handleArchive(projectId) {
    setBusy(true);
    setActionError("");

    try {
      await archiveProject(projectId);
      refresh();
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Unable to archive project."
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
        <p className="text-app-muted">
          Manage your saved website projects.
        </p>

        <Link
          to="/projects/new"
          className="inline-flex items-center justify-center gap-2 rounded-lg bg-app-primary px-4 py-3 text-sm font-medium text-white hover:bg-app-primary-hover"
        >
          <Plus className="size-4" />
          New Project
        </Link>
      </div>

      <div className="flex max-w-md items-center gap-3 rounded-lg border border-app-border bg-app-surface px-3">
        <Search className="size-5 shrink-0 text-app-muted" />

        <input
          aria-label="Search projects"
          placeholder="Search projects..."
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          className="min-w-0 flex-1 bg-transparent py-3 text-sm"
        />
      </div>

      {actionError && (
        <p role="alert" className="text-sm text-app-danger">
          {actionError}
        </p>
      )}

      {loading ? (
        <p role="status" className="text-app-muted">
          Loading projects...
        </p>
      ) : error ? (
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
      ) : (
        <ProjectList
          projects={filteredProjects}
          onRename={handleRename}
          onArchive={handleArchive}
          busy={busy}
        />
      )}
    </div>
  );
}