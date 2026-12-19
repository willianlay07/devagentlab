import {
  api,
  PREVIEW_ORIGIN,
} from "./client.js";

export function createPreview(projectId, signal) {
  return api.request(
    `/projects/${encodeURIComponent(projectId)}/preview`,
    {
      method: "POST",
      signal,
    }
  );
}

export function validatePreviewUrl(value) {
  const url = new URL(value);
  const expectedOrigin = new URL(PREVIEW_ORIGIN).origin;

  if (
    !["http:", "https:"].includes(url.protocol) ||
    url.origin !== expectedOrigin ||
    url.username ||
    url.password ||
    !/^\/preview\/[^/]+\/index\.html$/.test(url.pathname)
  ) {
    throw new Error("Invalid website preview URL.");
  }

  return url.href;
}