import { LoaderCircle } from "lucide-react";

const STATUS_STYLES = {
  queued: "text-app-warning bg-app-warning/10",
  running: "text-app-primary bg-app-primary/10",
  completed: "text-app-success bg-app-success/10",
  failed: "text-app-danger bg-app-danger/10",
  cancelled: "text-app-muted bg-app-muted/10",
  interrupted: "text-app-warning bg-app-warning/10",
};

function formatNumber(value, digits = 0) {
  if (
    value == null ||
    !Number.isFinite(Number(value))
  ) {
    return "—";
  }

  return Number(value).toLocaleString("en-US", {
    maximumFractionDigits: digits,
  });
}

function formatCost(value) {
  if (
    value == null ||
    !Number.isFinite(Number(value))
  ) {
    return "—";
  }

  return `$${Number(value).toFixed(4)}`;
}

function Metric({ label, value }) {
  return (
    <div className="min-w-0 rounded-lg bg-app-bg p-3">
      <p className="text-xs text-app-muted">
        {label}
      </p>

      <p className="mt-1 break-words text-lg font-semibold">
        {value}
      </p>
    </div>
  );
}

export default function JobDetails({ job }) {
  if (!job) {
    return (
      <div className="rounded-xl border border-dashed border-app-border p-6 text-center">
        <p className="text-sm text-app-muted">
          No agent execution yet.
        </p>
      </div>
    );
  }

  const result = job.result;
  const usage = result?.usage;
  const evaluation = result?.evaluation;

  const active =
    job.status === "queued" ||
    job.status === "running";

  const statusStyle =
    STATUS_STYLES[job.status] ??
    "text-app-muted bg-app-muted/10";

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-app-border bg-app-surface p-4">
        <div className="flex items-center justify-between gap-3">
          <h3 className="font-medium capitalize">
            {job.operation} Website
          </h3>

          <span
            className={`rounded-full px-3 py-1 text-xs capitalize ${statusStyle}`}
          >
            {job.status}
          </span>
        </div>

        <div
          role="status"
          aria-live="polite"
          className="mt-4 space-y-2"
        >
          <div className="flex items-center gap-2">
            {active && (
              <LoaderCircle className="size-4 shrink-0 animate-spin text-app-primary" />
            )}

            <p className="text-sm font-medium capitalize">
              {job.stage?.replaceAll("_", " ") ||
                "Waiting for execution"}
            </p>
          </div>

          <p className="whitespace-pre-wrap break-words text-sm text-app-muted">
            {job.message || "No status message available."}
          </p>
        </div>

        {job.error && (
          <p
            role="alert"
            className="mt-4 whitespace-pre-wrap break-words text-sm text-app-danger"
          >
            {typeof job.error === "string"
              ? job.error
              : JSON.stringify(job.error)}
          </p>
        )}

        {result?.summary && (
          <div className="mt-4 border-t border-app-border pt-4">
            <h4 className="mb-2 text-sm font-medium">
              Execution Summary
            </h4>

            <p className="whitespace-pre-wrap break-words text-sm text-app-muted">
              {result.summary}
            </p>
          </div>
        )}
      </div>

      {usage && (
        <section className="rounded-xl border border-app-border bg-app-surface p-4">
          <h3 className="mb-3 font-medium">
            Usage & Cost
          </h3>

          <div className="grid grid-cols-2 gap-3">
            <Metric
              label="Input Tokens"
              value={formatNumber(usage.total_input_tokens)}
            />

            <Metric
              label="Output Tokens"
              value={formatNumber(usage.total_output_tokens)}
            />

            <Metric
              label="Total Tokens"
              value={formatNumber(usage.total_tokens)}
            />

            <Metric
              label="Model Calls"
              value={formatNumber(usage.model_calls)}
            />

            <Metric
              label="Estimated Cost (USD)"
              value={formatCost(usage.estimated_cost_usd)}
            />

            <Metric
              label="Execution Time"
              value={
                usage.execution_seconds == null
                  ? "—"
                  : `${formatNumber(
                      usage.execution_seconds,
                      2
                    )}s`
              }
            />

            <Metric
              label="Token Budget"
              value={formatNumber(usage.max_task_tokens)}
            />

            <Metric
              label="Cost Budget"
              value={formatCost(usage.max_task_cost_usd)}
            />
          </div>

          {usage.budget_exceeded && (
            <p className="mt-3 text-sm text-app-warning">
              Task budget exceeded.
            </p>
          )}
        </section>
      )}

      {evaluation && (
        <section className="rounded-xl border border-app-border bg-app-surface p-4">
          <div className="mb-3 flex items-center justify-between gap-3">
            <h3 className="font-medium">
              Website Evaluation
            </h3>

            <span
              className={`rounded-full px-3 py-1 text-xs ${
                evaluation.passed === true
                  ? "bg-app-success/10 text-app-success"
                  : evaluation.passed === false
                    ? "bg-app-warning/10 text-app-warning"
                    : "bg-app-muted/10 text-app-muted"
              }`}
            >
              {evaluation.passed === true
                ? "Passed"
                : evaluation.passed === false
                  ? "Not Passed"
                  : "Not Reported"}
            </span>
          </div>

          <div className="grid grid-cols-2 gap-3">
            <Metric
              label="Quality Score"
              value={formatNumber(evaluation.score, 2)}
            />

            <Metric
              label="Errors"
              value={formatNumber(evaluation.total_errors)}
            />

            <Metric
              label="Warnings"
              value={formatNumber(evaluation.total_warnings)}
            />

            <Metric
              label="Status"
              value={evaluation.status ?? "—"}
            />
          </div>
        </section>
      )}

      {result && (
        <section className="rounded-xl border border-app-border bg-app-surface p-4">
          <h3 className="mb-3 font-medium">
            Execution Outcomes
          </h3>

          <dl className="space-y-2 text-sm">
            <div className="flex justify-between gap-3">
              <dt className="text-app-muted">
                Correction
              </dt>

              <dd className="break-words">
                {result.correction_status ?? "—"}
              </dd>
            </div>

            <div className="flex justify-between gap-3">
              <dt className="text-app-muted">
                Modification
              </dt>

              <dd className="break-words">
                {result.modification_status ?? "—"}
              </dd>
            </div>

            {result.rolled_back === true && (
              <p className="text-app-warning">
                Website changes were rolled back.
              </p>
            )}
          </dl>

          {result.generated_files?.length > 0 && (
            <div className="mt-4 border-t border-app-border pt-4">
              <h4 className="mb-2 text-sm font-medium">
                Generated Files
              </h4>

              <ul className="space-y-1 font-mono text-xs text-app-muted">
                {result.generated_files.map((file) => (
                  <li key={file} className="break-all">
                    {file}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </section>
      )}
    </div>
  );
}