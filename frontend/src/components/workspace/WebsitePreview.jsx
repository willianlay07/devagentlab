import {
  useEffect,
  useRef,
  useState,
} from "react";

import {
  Monitor,
  Smartphone,
  RefreshCw,
  Download,
} from "lucide-react";

import { ApiError } from "../../api/client.js";

import {
  createPreview,
  validatePreviewUrl,
} from "../../api/preview.js";

import {
  downloadWebsite,
  buildDownloadFilename,
} from "../../api/export.js";

export default function WebsitePreview({
  projectId,
  projectName,
}) {
  const [ticket, setTicket] = useState(null);
  const [device, setDevice] = useState("desktop");
  const [loading, setLoading] = useState(false);
  const [expired, setExpired] = useState(false);
  const [error, setError] = useState("");

  const [downloading, setDownloading] = useState(false);
  const [downloadError, setDownloadError] = useState("");
  const downloadRef = useRef(null);

  const requestRef = useRef(null);

  useEffect(() => {
    return () => {
      requestRef.current?.abort();
      downloadRef.current?.abort();
    };
  }, []);

  useEffect(() => {
    if (!ticket) return;

    const timerId = setTimeout(() => {
      setTicket(null);
      setExpired(true);
    }, Math.max(0, ticket.expiresAt - Date.now()));

    return () => clearTimeout(timerId);
  }, [ticket]);

  async function loadPreview() {
    if (loading) return;

    requestRef.current?.abort();

    const controller = new AbortController();
    requestRef.current = controller;

    setLoading(true);
    setTicket(null);
    setError("");
    setExpired(false);

    try {
      const response = await createPreview(
        projectId,
        controller.signal
      );

      if (controller.signal.aborted) return;

      const url = validatePreviewUrl(
        response.preview_url
      );

      const serverExpiry = Date.parse(
        response.expires_at
      );

      const ttl = Number(
        response.expires_in_seconds
      );

      const ttlExpiry =
        Number.isFinite(ttl) && ttl > 0
          ? Date.now() + ttl * 1000
          : Infinity;

      const expiresAt = Math.min(
        Number.isFinite(serverExpiry)
          ? serverExpiry
          : Infinity,
        ttlExpiry
      );

      if (
        !Number.isFinite(expiresAt) ||
        expiresAt <= Date.now()
      ) {
        throw new Error("Invalid preview expiration.");
      }

      setTicket({
        url,
        expiresAt,
      });
    } catch (err) {
      if (controller.signal.aborted) return;

      setError(
        err instanceof ApiError
          ? err.message
          : "Unable to load a valid website preview."
      );
    } finally {
      if (!controller.signal.aborted) {
        setLoading(false);
      }
    }
  }

  async function handleDownload() {
    if (downloading) return;

    setDownloading(true);
    setDownloadError("");

    const controller = new AbortController();
    downloadRef.current = controller;

    try {
      const blob = await downloadWebsite(
        projectId,
        controller.signal
      );

      if (controller.signal.aborted) return;

      const objectUrl = URL.createObjectURL(blob);

      const link = document.createElement("a");

      link.href = objectUrl;
      link.download = buildDownloadFilename(
        projectName
      );

      document.body.appendChild(link);

      try {
        link.click();
      } finally {
        link.remove();

        setTimeout(() => {
          URL.revokeObjectURL(objectUrl);
        }, 30000);
      }
    } catch (err) {
      if (controller.signal.aborted) return;

      setDownloadError(
        err instanceof ApiError
          ? err.message
          : "Unable to download website."
      );
    } finally {
      if (!controller.signal.aborted) {
        setDownloading(false);
      }
    }
  }

  return (
    <section className="overflow-hidden rounded-xl border border-app-border bg-app-surface">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-app-border p-4">
        <h2 className="font-semibold">
          Website Preview
        </h2>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            aria-label="Desktop preview"
            aria-pressed={device === "desktop"}
            onClick={() => setDevice("desktop")}
            className={`rounded-lg p-2 ${
              device === "desktop"
                ? "bg-app-primary text-white"
                : "text-app-muted hover:bg-app-hover"
            }`}
          >
            <Monitor className="size-4" />
          </button>

          <button
            type="button"
            aria-label="Mobile preview"
            aria-pressed={device === "mobile"}
            onClick={() => setDevice("mobile")}
            className={`rounded-lg p-2 ${
              device === "mobile"
                ? "bg-app-primary text-white"
                : "text-app-muted hover:bg-app-hover"
            }`}
          >
            <Smartphone className="size-4" />
          </button>

          <button
            type="button"
            onClick={loadPreview}
            disabled={loading}
            className="flex items-center gap-2 rounded-lg border border-app-border px-3 py-2 text-sm disabled:opacity-50"
          >
            <RefreshCw
              className={`size-4 ${
                loading ? "animate-spin" : ""
              }`}
            />

            {ticket ? "Refresh" : "Load Preview"}
          </button>

          <button
            type="button"
            onClick={handleDownload}
            disabled={downloading}
            className="flex items-center gap-2 rounded-lg bg-app-primary px-3 py-2 text-sm font-medium text-white hover:bg-app-primary-hover disabled:opacity-50"
          >
            <Download className="size-4" />

            {downloading ? "Downloading..." : "Download ZIP"}
          </button>
        </div>
      </div>

      {error && (
        <p
          role="alert"
          className="p-4 text-sm text-app-danger"
        >
          {error}
        </p>
      )}

      {downloadError && (
        <p
          role="alert"
          className="p-4 text-sm text-app-danger"
        >
          {downloadError}
        </p>
      )}

      {ticket ? (
        <div className="flex justify-center bg-app-bg p-2 sm:p-4">
          <iframe
            key={ticket.url}
            src={ticket.url}
            title="Generated website preview"
            sandbox="allow-scripts"
            referrerPolicy="no-referrer"
            className={`h-[65vh] min-h-[360px] rounded-lg border-0 bg-white ${
              device === "mobile"
                ? "w-[390px] max-w-full"
                : "w-full"
            }`}
          />
        </div>
      ) : (
        <div className="grid min-h-[360px] place-items-center p-6">
          <div className="max-w-sm space-y-3 text-center">
            <Monitor className="mx-auto size-10 text-app-muted" />

            <p className="text-sm text-app-muted">
              {loading
                ? "Preparing website preview..."
                : expired
                  ? "Preview expired. Load a new preview to continue."
                  : "Click Load Preview to view your generated website."}
            </p>
          </div>
        </div>
      )}
    </section>
  );
}