import { useState } from "react";
import { Link, useNavigate } from "react-router";
import { ArrowLeft, LoaderCircle, Sparkles } from "lucide-react";

import { ApiError } from "../api/client.js";
import { createProject } from "../api/projects.js";

export default function NewProjectPage() {
  const navigate = useNavigate();

  const [name, setName] = useState("");
  const [instruction, setInstruction] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState("");

  function handleTryExample() {
    if (name.trim() || instruction.trim()) {
      const confirmed = window.confirm(
        "Replace your current inputs with an example project?"
      );

      if (!confirmed) return;
    }

    setName("Studio North");

    setInstruction(
      `Create a modern, responsive single-page website for a
  creative design studio called Studio North.

  Include:
  - Hero section
  - Services section
  - Featured projects
  - About us section
  - Contact information
  - Responsive mobile navigation

  Use a navy blue and warm white color theme with clean
  typography.

  Use HTML, Tailwind CSS and vanilla JavaScript.
  Do not connect to a database or backend service.`
    );

    setError("");
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (
      submitting ||
      !name.trim() ||
      !instruction.trim()
    ) {
      return;
    }

    setSubmitting(true);
    setError("");

    try {
      const project = await createProject(
        name.trim(),
        instruction.trim()
      );

      navigate(`/projects/${project.project_id}`);
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to create project."
      );
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="mx-auto max-w-3xl">
      <Link
        to="/projects"
        className="mb-6 inline-flex items-center gap-2 text-sm text-app-muted hover:text-app-text"
      >
        <ArrowLeft className="size-4" />
        Back to My Projects
      </Link>

      <form
        onSubmit={handleSubmit}
        className="space-y-6 rounded-2xl border border-app-border bg-app-surface p-5 sm:p-8"
      >
        <div>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <h2 className="text-xl font-semibold">
              Describe your website
            </h2>

            <button
              type="button"
              onClick={handleTryExample}
              disabled={submitting}
              className="inline-flex items-center gap-2 rounded-lg border border-app-primary/40 px-3 py-2 text-sm font-medium text-app-primary hover:bg-app-primary/10 disabled:opacity-50"
            >
              <Sparkles className="size-4" />
              Try Example
            </button>
          </div>

          <p className="mt-2 text-sm text-app-muted">
            Create a responsive static website using
            HTML, Tailwind CSS and JavaScript.
          </p>
        </div>

        <div>
          <label
            htmlFor="project-name"
            className="mb-2 block text-sm font-medium"
          >
            Project Name
          </label>

          <input
            id="project-name"
            value={name}
            onChange={(e) => setName(e.target.value)}
            placeholder="e.g. Personal Portfolio"
            maxLength={120}
            required
            className="w-full rounded-lg border border-app-border bg-app-bg px-4 py-3"
          />
        </div>

        <div>
          <label
            htmlFor="instruction"
            className="mb-2 block text-sm font-medium"
          >
            Website Instructions
          </label>

          <textarea
            id="instruction"
            value={instruction}
            onChange={(e) => setInstruction(e.target.value)}
            placeholder="Describe the website you would like the AI agent to build..."
            maxLength={20000}
            rows={8}
            required
            className="w-full resize-y rounded-lg border border-app-border bg-app-bg px-4 py-3"
          />

          <p className="mt-1 text-right text-xs text-app-muted">
            {instruction.length.toLocaleString()} / 20,000
          </p>
        </div>

        <div className="rounded-lg border border-app-border bg-app-bg p-4 text-sm text-app-muted">
          DevAgent Lab currently supports responsive
          static websites without databases or backend
          application integrations.
        </div>

        {error && (
          <p role="alert" className="text-sm text-app-danger">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={
            submitting ||
            !name.trim() ||
            !instruction.trim()
          }
          className="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-app-primary px-5 py-3 font-medium text-white hover:bg-app-primary-hover disabled:opacity-50 sm:w-auto"
        >
          {submitting && (
            <LoaderCircle className="size-4 animate-spin" />
          )}

          {submitting ? "Creating..." : "Create Project"}
        </button>
      </form>
    </div>
  );
}