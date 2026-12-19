import {
  useCallback,
  useEffect,
  useState,
} from "react";

import { api, ApiError } from "../api/client.js";
import { AuthContext } from "./authContext.js";

export default function AuthProvider({ children }) {
  const [session, setSession] = useState({
    status: "checking",
    user: null,
    error: null,
  });

  const [checkVersion, setCheckVersion] = useState(0);
  const [loggingOut, setLoggingOut] = useState(false);

  const clearSession = useCallback(() => {
    api.setCsrfToken(null);

    setSession({
      status: "anonymous",
      user: null,
      error: null,
    });
  }, []);

  const setAuthenticatedSession = useCallback((data) => {
    api.setCsrfToken(data.csrf_token);

    setSession({
      status: "authenticated",
      user: {
        username: data.username,
      },
      error: null,
    });
  }, []);

  // Handle expired sessions from protected API requests.
  useEffect(() => {
    api.setUnauthorizedHandler(clearSession);

    return () => {
      api.setUnauthorizedHandler(null);
    };
  }, [clearSession]);

  // Restore the session when the application starts.
  useEffect(() => {
    const controller = new AbortController();

    async function restoreSession() {
      try {
        const data = await api.request("/auth/me", {
          signal: controller.signal,
        });

        if (!controller.signal.aborted) {
          setAuthenticatedSession(data);
        }
      } catch (error) {
        if (controller.signal.aborted) {
          return;
        }

        if (
          error instanceof ApiError &&
          error.status === 401
        ) {
          clearSession();
          return;
        }

        setSession({
          status: "error",
          user: null,
          error: "Unable to check your session. Please try again.",
        });
      }
    }

    restoreSession();

    return () => controller.abort();
  }, [
    checkVersion,
    clearSession,
    setAuthenticatedSession,
  ]);

  function retrySession() {
    setSession({
      status: "checking",
      user: null,
      error: null,
    });

    setCheckVersion((value) => value + 1);
  }

  async function login(username, password) {
    const data = await api.request("/auth/login", {
      method: "POST",
      body: {
        username,
        password,
      },
    });

    setAuthenticatedSession(data);
  }

  async function logout() {
    setLoggingOut(true);

    try {
      await api.request("/auth/logout", {
        method: "POST",
      });

      clearSession();
    } catch (error) {
      if (
        error instanceof ApiError &&
        error.status === 401
      ) {
        clearSession();
        return;
      }

      throw error;
    } finally {
      setLoggingOut(false);
    }
  }

  return (
    <AuthContext.Provider
      value={{
        ...session,
        login,
        logout,
        loggingOut,
        retrySession,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}