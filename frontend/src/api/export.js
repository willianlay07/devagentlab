import { api } from "./client.js";

export function downloadWebsite(
  projectId,
  signal
) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}/download`,
    {
      method: "GET",
      responseType: "blob",
      signal,
    }
  );
}

export function buildDownloadFilename(
  projectName
) {
  const name = projectName
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 80)
    .replace(/-+$/g, "");

  return `${name || "website"}.zip`;
}