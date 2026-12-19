import {
  describe,
  it,
  expect,
  vi,
  afterEach,
} from "vitest";

import {
  api,
  PREVIEW_ORIGIN,
} from "./client.js";

import {
  generateWebsite,
  modifyWebsite,
  listProjectJobs,
  getJob,
  cancelJob,
} from "./jobs.js";

import {
  createPreview,
  validatePreviewUrl,
} from "./preview.js";

import {
  isActiveJob,
} from "../hooks/useAgentWorkspace.js";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Agent Runtime API", () => {
  it("submits a generation job", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({
        job_id: "job_test",
        status: "queued",
      });

    await generateWebsite("proj_test");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test/generate",
      {
        method: "POST",
      }
    );
  });

  it("submits a modification job", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await modifyWebsite(
      "proj_test",
      "Change the background color"
    );

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test/modify",
      {
        method: "POST",
        body: {
          instruction: "Change the background color",
        },
      }
    );
  });

  it("retrieves project job history", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue([]);

    await listProjectJobs("proj_test");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test/jobs",
      { signal: undefined }
    );
  });

  it("retrieves a specific job", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await getJob("job_test");

    expect(request).toHaveBeenCalledWith(
      "/jobs/job_test",
      { signal: undefined }
    );
  });

  it("cancels a queued job", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await cancelJob("job_test");

    expect(request).toHaveBeenCalledWith(
      "/jobs/job_test/cancel",
      {
        method: "POST",
      }
    );
  });

  it("requests a preview ticket", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await createPreview("proj_test");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test/preview",
      {
        method: "POST",
        signal: undefined,
      }
    );
  });
});

describe("Preview URL validation", () => {
  it("accepts the configured preview origin", () => {
    const url = new URL(
      "/preview/test-ticket/index.html",
      PREVIEW_ORIGIN
    ).href;

    expect(validatePreviewUrl(url)).toBe(url);
  });

  it("rejects an untrusted origin", () => {
    expect(() =>
      validatePreviewUrl(
        "https://untrusted.example/preview/test/index.html"
      )
    ).toThrow();
  });

  it("rejects unexpected preview paths", () => {
    const url = new URL(
      "/api/private",
      PREVIEW_ORIGIN
    ).href;

    expect(() =>
      validatePreviewUrl(url)
    ).toThrow();
  });

  it("rejects JavaScript URLs", () => {
    expect(() =>
      validatePreviewUrl("javascript:alert(1)")
    ).toThrow();
  });
});

describe("Agent job states", () => {
  it.each(["queued", "running"])(
    "recognizes %s as active",
    (status) => {
      expect(isActiveJob({ status })).toBe(true);
    }
  );

  it.each([
    "completed",
    "failed",
    "cancelled",
    "interrupted",
  ])(
    "recognizes %s as inactive",
    (status) => {
      expect(isActiveJob({ status })).toBe(false);
    }
  );

  it("handles a missing job", () => {
    expect(isActiveJob(null)).toBe(false);
  });
});