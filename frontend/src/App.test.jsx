import { describe, it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";
import { MemoryRouter } from "react-router";

import App from "./App.jsx";
import { AuthContext } from "./context/authContext.js";

function renderApp(
  path,
  status = "authenticated"
) {
  const auth = {
    status,
    user:
      status === "authenticated"
        ? { username: "admin" }
        : null,
    error: null,
    loggingOut: false,
    login: async () => {},
    logout: async () => {},
    retrySession: () => {},
  };

  return renderToStaticMarkup(
    <MemoryRouter initialEntries={[path]}>
      <AuthContext.Provider value={auth}>
        <App />
      </AuthContext.Provider>
    </MemoryRouter>
  );
}

describe("DevAgent Lab application", () => {
  it("renders the admin login page", () => {
    const html = renderApp("/login", "anonymous");

    expect(html).toContain("Sign in");
    expect(html).toContain("Username");
    expect(html).toContain("Password");
  });

  it("renders the authenticated dashboard", () => {
    const html = renderApp("/dashboard");

    expect(html).toContain("Build your next website.");
  });

  it("renders responsive navigation", () => {
    const html = renderApp("/dashboard");

    expect(html).toContain("My Projects");
    expect(html).toContain("mobile-navigation");
    expect(html).toContain("Logout");
  });

  it("renders the projects page", () => {
    const html = renderApp("/projects");

    expect(html).toContain("Search projects");
  });

  it("renders the new project form", () => {
    const html = renderApp("/projects/new");

    expect(html).toContain("Project Name");
    expect(html).toContain("Website Instructions");
  });

  it("renders the agent workspace loading state", () => {
    const html = renderApp("/projects/proj_test");

    expect(html).toContain("Agent Workspace");
    expect(html).toContain("Loading project workspace...");
  });

  it("does not render the dashboard for anonymous users", () => {
    const html = renderApp("/dashboard", "anonymous");

    expect(html).not.toContain("Build your next website.");
    expect(html).not.toContain("desktop-sidebar");
  });

  it("displays the session loading state", () => {
    const html = renderApp("/dashboard", "checking");

    expect(html).toContain("Checking your session...");
    expect(html).not.toContain("desktop-sidebar");
  });

  it("renders connection check without the application layout", () => {
    const html = renderApp("/setup");

    expect(html).not.toContain("desktop-sidebar");
  });
});