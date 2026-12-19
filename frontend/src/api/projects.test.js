import {
  describe,
  it,
  expect,
  vi,
  afterEach,
} from "vitest";

import { api } from "./client.js";

import {
  listProjects,
  createProject,
  getProject,
  renameProject,
  archiveProject,
} from "./projects.js";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Project API", () => {
  it("lists projects", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue([]);

    expect(await listProjects()).toEqual([]);

    expect(request).toHaveBeenCalledWith(
      "/projects",
      { signal: undefined }
    );
  });

  it("creates a draft project", async () => {
    const project = {
      project_id: "proj_test",
      status: "draft",
    };

    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue(project);

    expect(
      await createProject(
        "Portfolio",
        "Create a personal portfolio"
      )
    ).toEqual(project);

    expect(request).toHaveBeenCalledWith(
      "/projects",
      {
        method: "POST",
        body: {
          name: "Portfolio",
          instruction: "Create a personal portfolio",
        },
      }
    );
  });

  it("retrieves a project", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await getProject("proj_test");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test",
      { signal: undefined }
    );
  });

  it("renames a project", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue({});

    await renameProject("proj_test", "Updated Name");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test",
      {
        method: "PATCH",
        body: { name: "Updated Name" },
      }
    );
  });

  it("archives a project", async () => {
    const request = vi
      .spyOn(api, "request")
      .mockResolvedValue(null);

    await archiveProject("proj_test");

    expect(request).toHaveBeenCalledWith(
      "/projects/proj_test",
      { method: "DELETE" }
    );
  });
});