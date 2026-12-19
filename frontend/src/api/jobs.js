import { api } from "./client.js";

export function generateWebsite(projectId) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}/generate`,
    {
      method: "POST",
    }
  );
}

export function modifyWebsite(projectId, instruction) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}/modify`,
    {
      method: "POST",
      body: { instruction },
    }
  );
}

export function listProjectJobs(projectId, signal) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}/jobs`,
    {
      signal,
    }
  );
}

export function getJob(jobId, signal) {
  return api.request(
    `/jobs/${encodeURIComponent(jobId)}`,
    {
      signal,
    }
  );
}

export function cancelJob(jobId) {
  return api.request(
    `/jobs/${encodeURIComponent(jobId)}/cancel`,
    {
      method: "POST",
    }
  );
}