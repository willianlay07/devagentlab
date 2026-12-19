import { useEffect, useState } from "react";
import { listProjects } from "../api/projects.js";

export default function useProjects() {
  const [revision, setRevision] = useState(0);

  const [state, setState] = useState({
    projects: [],
    loading: true,
    error: null,
  });

  useEffect(() => {
    const controller = new AbortController();

    async function loadProjects() {
      try {
        const projects = await listProjects(
          controller.signal
        );

        if (!controller.signal.aborted) {
          setState({
            projects,
            loading: false,
            error: null,
          });
        }
      } catch {
        if (!controller.signal.aborted) {
          setState({
            projects: [],
            loading: false,
            error: "Unable to load projects.",
          });
        }
      }
    }

    loadProjects();

    return () => controller.abort();
  }, [revision]);

  function refresh() {
    setState((previous) => ({
      ...previous,
      loading: true,
      error: null,
    }));

    setRevision((value) => value + 1);
  }

  return {
    ...state,
    refresh,
  };
}