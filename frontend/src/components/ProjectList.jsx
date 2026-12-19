import { useState } from "react";
import { Link } from "react-router";
import {
  FolderOpen,
  Pencil,
  Archive,
  ArrowRight,
} from "lucide-react";

import ProjectStatus from "./ProjectStatus.jsx";

function ProjectItem({
  project,
  onRename,
  onArchive,
  busy,
}) {
  const [editing, setEditing] = useState(false);
  const [name, setName] = useState(project.name);

  async function handleRename(event) {
    event.preventDefault();

    if (!name.trim() || busy) return;

    const success = await onRename(
      project.project_id,
      name.trim()
    );

    if (success) {
      setEditing(false);
    }
  }

  function handleArchive() {
    const confirmed = window.confirm(
      `Archive "${project.name}"?`
    );

    if (confirmed) {
      onArchive(project.project_id);
    }
  }

  return (
    <article className="rounded-xl border border-app-border bg-app-surface p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <div className="grid size-10 shrink-0 place-items-center rounded-lg bg-app-primary/10">
          <FolderOpen className="size-5 text-app-primary" />
        </div>

        <div className="min-w-0 flex-1">
          <Link
            to={`/projects/${project.project_id}`}
            className="break-all font-medium hover:text-app-primary"
          >
            {project.name}
          </Link>

          <p className="mt-1 text-xs text-app-muted">
            Updated{" "}
            {new Date(project.updated_at).toLocaleString()}
          </p>
        </div>

        <ProjectStatus status={project.status} />
      </div>

      {editing && (
        <form
          onSubmit={handleRename}
          className="mt-4 flex flex-wrap gap-2"
        >
          <input
            aria-label="Project name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            maxLength={120}
            required
            autoFocus
            className="min-w-0 flex-1 rounded-lg border border-app-border bg-app-bg px-3 py-2"
          />

          <button
            type="submit"
            disabled={busy || !name.trim()}
            className="rounded-lg bg-app-primary px-3 py-2 text-sm text-white disabled:opacity-50"
          >
            Save
          </button>

          <button
            type="button"
            onClick={() => setEditing(false)}
            disabled={busy}
            className="rounded-lg border border-app-border px-3 py-2 text-sm"
          >
            Cancel
          </button>
        </form>
      )}

      <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-app-border pt-3">
        {onRename && !editing && (
          <button
            type="button"
            disabled={busy}
            onClick={() => {
              setName(project.name);
              setEditing(true);
            }}
            className="flex items-center gap-1.5 text-sm text-app-muted hover:text-app-text disabled:opacity-50"
          >
            <Pencil className="size-4" />
            Rename
          </button>
        )}

        {onArchive && (
          <button
            type="button"
            disabled={busy}
            onClick={handleArchive}
            className="flex items-center gap-1.5 text-sm text-app-muted hover:text-app-danger disabled:opacity-50"
          >
            <Archive className="size-4" />
            Archive
          </button>
        )}

        <Link
          to={`/projects/${project.project_id}`}
          className="ml-auto flex items-center gap-1.5 text-sm text-app-primary"
        >
          Open
          <ArrowRight className="size-4" />
        </Link>
      </div>
    </article>
  );
}

export default function ProjectList({
  projects,
  onRename,
  onArchive,
  busy = false,
}) {
  if (projects.length === 0) {
    return (
      <div className="rounded-xl border border-dashed border-app-border p-8 text-center">
        <p className="text-app-muted">
          No projects found.
        </p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 gap-4 xl:grid-cols-2">
      {projects.map((project) => (
        <ProjectItem
          key={project.project_id}
          project={project}
          onRename={onRename}
          onArchive={onArchive}
          busy={busy}
        />
      ))}
    </div>
  );
}