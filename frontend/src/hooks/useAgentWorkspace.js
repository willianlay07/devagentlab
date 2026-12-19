import { useEffect, useState } from "react";

import { ApiError } from "../api/client.js";
import { getProject } from "../api/projects.js";
import { listProjectJobs } from "../api/jobs.js";

export function isActiveJob(job) {
  return (
    job?.status === "queued" ||
    job?.status === "running"
  );
}

export default function useAgentWorkspace(projectId) {
  const [revision, setRevision] = useState(0);

  const [state, setState] = useState({
    project: null,
    jobs: [],
    loading: true,
    error: null,
  });

  useEffect(() => {
    const controller = new AbortController();

    let timerId;

    async function loadWorkspace() {
      let nextDelay;

      try {
        const [project, jobs] = await Promise.all([
          getProject(projectId, controller.signal),
          listProjectJobs(projectId, controller.signal),
        ]);

        if (controller.signal.aborted) {
          return;
        }

        setState({
          project,
          jobs,
          loading: false,
          error: null,
        });

        // Poll frequently while the agent is working.
        nextDelay = jobs.some(isActiveJob)
          ? 2000
          : 10000;
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }

        if (
          error instanceof ApiError &&
          error.status === 404
        ) {
          setState({
            project: null,
            jobs: [],
            loading: false,
            error: "Project not found.",
          });

          return;
        }

        setState((previous) => ({
          ...previous,
          loading: false,
          error: "Unable to refresh workspace.",
        }));

        nextDelay = 5000;
      }

      if (!controller.signal.aborted) {
        timerId = setTimeout(
          loadWorkspace,
          nextDelay
        );
      }
    }

    loadWorkspace();

    return () => {
      controller.abort();
      clearTimeout(timerId);
    };
  }, [projectId, revision]);

  function refresh() {
    setState((previous) => ({
      ...previous,
      loading: true,
      error: null,
    }));

    setRevision((value) => value + 1);
  }

  const activeJob =
    state.jobs.find(isActiveJob) ?? null;

  const latestJob =
    state.jobs[0] ?? null;

  return {
    ...state,
    activeJob,
    latestJob,
    refresh,
  };
}