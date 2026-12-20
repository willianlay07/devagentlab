import { useState } from "react";
import { Navigate, useLocation } from "react-router";
import { Terminal, LoaderCircle } from "lucide-react";

import { useAuth } from "../context/authContext.js";
import { ApiError } from "../api/client.js";

export default function LoginPage() {
  const {
    status,
    login,
    error: sessionError,
    retrySession,
  } = useAuth();

  const location = useLocation();

  const [username, setUsername] = useState("admin");
  const [password, setPassword] = useState("0303492C@");
  const [error, setError] = useState("");
  const [submitting, setSubmitting] = useState(false);

  const previousPath = location.state?.from;

  const destination =
    typeof previousPath === "string" &&
    previousPath.startsWith("/") &&
    !previousPath.startsWith("//") &&
    !previousPath.startsWith("/login")
      ? previousPath
      : "/dashboard";

  if (status === "authenticated") {
    return <Navigate to={destination} replace />;
  }

  async function handleSubmit(event) {
    event.preventDefault();

    if (submitting) return;

    setError("");
    setSubmitting(true);

    try {
      await login(username.trim(), password);
    } catch (err) {
      if (
        err instanceof ApiError &&
        err.status === 401
      ) {
        setError("Invalid username or password.");
      } else {
        setError(
          "Unable to sign in. Please check your connection."
        );
      }
    } finally {
      setPassword("");
      setSubmitting(false);
    }
  }

  return (
    <div className="grid min-h-dvh place-items-center p-5">
      <div className="w-full max-w-md">
        <div className="mb-8 text-center">
          <div className="mx-auto mb-4 grid size-14 place-items-center rounded-2xl bg-app-primary">
            <Terminal className="size-7 text-white" />
          </div>

          <h1 className="text-2xl font-bold">
            DevAgent Lab
          </h1>

          <p className="mt-2 text-sm text-app-muted">
            Autonomous AI Coding Agent
          </p>
        </div>

        <div className="rounded-2xl border border-app-border bg-app-surface p-6 sm:p-8">
          <h2 className="text-xl font-semibold">
            Sign in
          </h2>

          <p className="mt-1 text-sm text-app-muted">
            Access your project workspace.
          </p>

          {status === "error" && (
            <div className="mt-4 space-y-2 text-sm">
              <p role="alert" className="text-app-danger">
                {sessionError}
              </p>

              <button
                type="button"
                onClick={retrySession}
                className="text-app-primary underline"
              >
                Retry connection
              </button>
            </div>
          )}

          <form
            onSubmit={handleSubmit}
            className="mt-6 space-y-5"
          >
            <div>
              <label
                htmlFor="username"
                className="mb-2 block text-sm font-medium"
              >
                Username
              </label>

              <input
                id="username"
                autoComplete="username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full rounded-lg border border-app-border bg-app-bg px-4 py-3"
              />
            </div>

            <div>
              <label
                htmlFor="password"
                className="mb-2 block text-sm font-medium"
              >
                Password
              </label>

              <input
                id="password"
                type="password"
                autoComplete="current-password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full rounded-lg border border-app-border bg-app-bg px-4 py-3"
              />
            </div>

            {error && (
              <p role="alert" className="text-sm text-app-danger">
                {error}
              </p>
            )}

            <button
              type="submit"
              disabled={
                submitting ||
                status === "checking" ||
                !username.trim() ||
                !password
              }
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-app-primary px-4 py-3 font-medium text-white hover:bg-app-primary-hover disabled:opacity-50"
            >
              {(submitting || status === "checking") && (
                <LoaderCircle className="size-4 animate-spin" />
              )}

              {submitting
                ? "Signing in..."
                : status === "checking"
                  ? "Checking session..."
                  : "Sign in"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}