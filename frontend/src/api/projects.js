import { api } from "./client.js";

export function listProjects(signal) {
  return api.request("/projects", {
    signal,
  });
}

export function createProject(name, instruction) {
  return api.request("/projects", {
    method: "POST",
    body: {
      name,
      instruction,
    },
  });
}

export function getProject(projectId, signal) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}`,
    { signal }
  );
}

export function renameProject(projectId, name) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}`,
    {
      method: "PATCH",
      body: { name },
    }
  );
}

export function archiveProject(projectId) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}`,
    {
      method: "DELETE",
    }
  );
}