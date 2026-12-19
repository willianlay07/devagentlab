import { useState } from "react";
import { Link, useParams } from "react-router";

import {
  ArrowLeft,
  Play,
  RefreshCw,
  Send,
  Monitor,
} from "lucide-react";

import { ApiError } from "../api/client.js";

import {
  generateWebsite,
  modifyWebsite,
  cancelJob,
} from "../api/jobs.js";

import useAgentWorkspace from "../hooks/useAgentWorkspace.js";

import ProjectStatus from "../components/ProjectStatus.jsx";
import JobDetails from "../components/workspace/JobDetails.jsx";
import WebsitePreview from "../components/workspace/WebsitePreview.jsx";

function Workspace({ projectId }) {
  const {
    project,
    jobs,
    activeJob,
    latestJob,
    loading,
    error,
    refresh,
  } = useAgentWorkspace(projectId);

  const [instruction, setInstruction] = useState("");
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");

  const displayedJob = activeJob ?? latestJob;

  const controlsLocked =
    loading ||
    Boolean(error) ||
    busy ||
    Boolean(activeJob);

  const canGenerate =
    project?.status === "draft" &&
    !project.workspace_id;

  const canModify =
    Boolean(project?.workspace_id) &&
    ["ready", "needs_review"].includes(project.status);

  const canPreview =
    project?.status === "ready" &&
    !controlsLocked;

  async function runAction(action) {
    if (busy || loading || error) {
      return false;
    }

    setBusy(true);
    setActionError("");

    try {
      await action();
      return true;
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "Request failed. Check the job history before trying again."
      );

      return false;
    } finally {
      refresh();
      setBusy(false);
    }
  }

  function handleGenerate() {
    if (!canGenerate || controlsLocked) return;

    runAction(() => generateWebsite(projectId));
  }

  async function handleModify(event) {
    event.preventDefault();

    if (
      !canModify ||
      controlsLocked ||
      !instruction.trim()
    ) {
      return;
    }

    const success = await runAction(() =>
      modifyWebsite(
        projectId,
        instruction.trim()
      )
    );

    if (success) {
      setInstruction("");
    }
  }

  function handleCancel() {
    if (activeJob?.status !== "queued") {
      return;
    }

    runAction(() => cancelJob(activeJob.job_id));
  }

  if (!project && loading) {
    return (
      <p role="status" className="text-app-muted">
        Loading project workspace...
      </p>
    );
  }

  if (!project) {
    return (
      <div className="space-y-4">
        <p role="alert" className="text-app-danger">
          {error || "Project unavailable."}
        </p>

        <button
          onClick={refresh}
          className="rounded-lg border border-app-border px-4 py-2"
        >
          Retry
        </button>

        <Link
          to="/projects"
          className="ml-3 text-sm text-app-primary"
        >
          Back to My Projects
        </Link>
      </div>
    );
  }

  return (
    <div className="min-w-0 space-y-6">
      {/* Project header */}
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div className="min-w-0">
          <Link
            to="/projects"
            className="mb-2 inline-flex items-center gap-2 text-sm text-app-muted hover:text-app-text"
          >
            <ArrowLeft className="size-4" />
            My Projects
          </Link>

          <div className="flex flex-wrap items-center gap-3">
            <h2 className="break-all text-xl font-semibold sm:text-2xl">
              {project.name}
            </h2>

            <ProjectStatus status={project.status} />
          </div>
        </div>

        <button
          onClick={refresh}
          disabled={loading || busy}
          className="flex items-center gap-2 rounded-lg border border-app-border px-3 py-2 text-sm disabled:opacity-50"
        >
          <RefreshCw className="size-4" />
          Refresh
        </button>
      </div>

      {error && (
        <p role="alert" className="text-sm text-app-danger">
          {error} Waiting to reconnect...
        </p>
      )}

      {actionError && (
        <p role="alert" className="text-sm text-app-danger">
          {actionError}
        </p>
      )}

      <div className="grid grid-cols-1 items-start gap-6 xl:grid-cols-[minmax(0,400px)_minmax(0,1fr)]">

        {/* Agent control panel */}
        <div className="min-w-0 space-y-4">
          <section className="rounded-xl border border-app-border bg-app-surface p-4">
            <h3 className="mb-3 font-medium">
              Original Instructions
            </h3>

            <p className="max-h-48 overflow-y-auto whitespace-pre-wrap break-words text-sm text-app-muted">
              {project.original_instruction}
            </p>

            {canGenerate && (
              <>
                <button
                  type="button"
                  onClick={handleGenerate}
                  disabled={controlsLocked}
                  className="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-app-primary px-4 py-3 font-medium text-white hover:bg-app-primary-hover disabled:opacity-50"
                >
                  <Play className="size-4" />

                  {activeJob
                    ? "Generation in progress"
                    : busy
                      ? "Submitting..."
                      : "Generate Website"}
                </button>

                <p className="mt-2 text-xs text-app-muted">
                  Generation consumes your configured
                  task token and cost budget.
                </p>
              </>
            )}
          </section>

          {/* Active or latest job */}
          <section className="space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <h3 className="font-semibold">
                Agent Activity
              </h3>

              {activeJob?.status === "queued" && (
                <button
                  type="button"
                  onClick={handleCancel}
                  disabled={busy || loading || Boolean(error)}
                  className="text-sm text-app-danger disabled:opacity-50"
                >
                  Cancel Job
                </button>
              )}
            </div>

            <JobDetails job={displayedJob} />
          </section>

          {/* Website modification */}
          {canModify && (
            <form
              onSubmit={handleModify}
              className="space-y-3 rounded-xl border border-app-border bg-app-surface p-4"
            >
              <label
                htmlFor="follow-up-instruction"
                className="block font-medium"
              >
                Follow-up Instructions
              </label>

              <textarea
                id="follow-up-instruction"
                value={instruction}
                onChange={(e) =>
                  setInstruction(e.target.value)
                }
                placeholder="e.g. Change the website to a navy blue theme..."
                disabled={controlsLocked}
                maxLength={20000}
                rows={4}
                required
                className="w-full resize-y rounded-lg border border-app-border bg-app-bg p-3 text-sm disabled:opacity-50"
              />

              <button
                type="submit"
                disabled={
                  controlsLocked ||
                  !instruction.trim()
                }
                className="flex w-full items-center justify-center gap-2 rounded-lg bg-app-primary px-4 py-3 font-medium text-white hover:bg-app-primary-hover disabled:opacity-50"
              >
                <Send className="size-4" />

                {busy
                  ? "Submitting..."
                  : "Submit Modification"}
              </button>
            </form>
          )}
        </div>

        {/* Website preview and task history */}
        <div className="min-w-0 space-y-4">
          {canPreview ? (
            <WebsitePreview
              key={`${project.project_id}:${project.latest_task_id ?? project.updated_at}`}
              projectId={projectId}
              projectName={project.name}
            />
          ) : (
            <section className="grid min-h-[360px] place-items-center rounded-xl border border-app-border bg-app-surface p-6">
              <div className="max-w-sm space-y-3 text-center">
                <Monitor className="mx-auto size-10 text-app-muted" />

                <h3 className="font-medium">
                  Website Preview
                </h3>

                <p className="text-sm text-app-muted">
                  {activeJob || busy
                    ? "Preview will be available after the agent completes its work successfully."
                    : loading || error
                      ? "Waiting for the current project status."
                      : project.status === "needs_review"
                        ? "This project requires review before preview is available."
                        : "Generate your website to make the preview available."}
                </p>
              </div>
            </section>
          )}

          {/* Persistent job history */}
          <section className="space-y-3 rounded-xl border border-app-border bg-app-surface p-4">
            <h3 className="font-semibold">
              Job History
            </h3>

            {jobs.length === 0 ? (
              <p className="text-sm text-app-muted">
                No jobs submitted yet.
              </p>
            ) : (
              jobs.map((job) => (
                <details
                  key={job.job_id}
                  className="rounded-lg border border-app-border p-3"
                >
                  <summary className="cursor-pointer text-sm">
                    <span className="capitalize">
                      {job.operation} — {job.status}
                    </span>

                    <span className="mt-1 block text-xs text-app-muted">
                      {new Date(
                        job.created_at
                      ).toLocaleString()}
                    </span>
                  </summary>

                  <div className="mt-3">
                    <JobDetails job={job} />
                  </div>
                </details>
              ))
            )}
          </section>
        </div>
      </div>
    </div>
  );
}

export default function AgentWorkspacePage() {
  const { projectId } = useParams();

  return (
    <Workspace
      key={projectId}
      projectId={projectId}
    />
  );
}