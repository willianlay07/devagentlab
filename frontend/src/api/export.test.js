import {
  describe,
  it,
  expect,
  vi,
  afterEach,
} from "vitest";

import {
  api,
  createApiClient,
} from "./client.js";

import {
  downloadWebsite,
  buildDownloadFilename,
} from "./export.js";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Website Export API", () => {
  it("requests a website ZIP download", async () => {
    const blob = new Blob(["test"], {
      type: "application/zip",
    });

    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue(blob);

    expect(
      await downloadWebsite("proj_test")
    ).toBe(blob);

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test/download",
      {
        method: "GET",
        responseType: "blob",
        signal: undefined,
      }
    );
  });

  it("handles a binary API response", async () => {
    const client = createApiClient(
      "http://127.0.0.1:8000/api",
      async () =>
        new Response("test", {
          status: 200,
          headers: {
            "Content-Type": "application/zip",
          },
        })
    );

    const result = await client.request(
      "/projects/proj_test/download",
      {
        responseType: "blob",
      }
    );

    expect(result).toBeInstanceOf(Blob);
    expect(await result.text()).toBe("test");
  });

  it("builds a safe download filename", () => {
    expect(
      buildDownloadFilename("Studio North")
    ).toBe("studio-north.zip");
  });

  it("handles an empty download filename", () => {
    expect(
      buildDownloadFilename("!!!")
    ).toBe("website.zip");
  });
});