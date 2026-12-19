import { describe, it, expect } from "vitest";
import { renderToStaticMarkup } from "react-dom/server";

import JobDetails from "./JobDetails.jsx";

describe("JobDetails", () => {
  it("renders an empty state", () => {
    const html = renderToStaticMarkup(
      <JobDetails job={null} />
    );

    expect(html).toContain("No agent execution yet.");
  });

  it("renders active job progress", () => {
    const job = {
      operation: "generate",
      status: "running",
      stage: "coding",
      message: "Generating website files",
    };

    const html = renderToStaticMarkup(
      <JobDetails job={job} />
    );

    expect(html).toContain("running");
    expect(html).toContain("coding");
    expect(html).toContain("Generating website files");
  });

  it("renders actual usage and evaluation results", () => {
    const job = {
      operation: "generate",
      status: "completed",
      stage: "completed",
      message: "Website completed",
      result: {
        summary: "Website generated successfully",
        generated_files: [
          "index.html",
          "assets/css/output.css",
        ],
        usage: {
          total_input_tokens: 10000,
          total_output_tokens: 2000,
          total_tokens: 12000,
          model_calls: 4,
          estimated_cost_usd: 0.11,
          execution_seconds: 35,
          max_task_tokens: 300000,
          max_task_cost_usd: 2,
          budget_exceeded: false,
        },
        evaluation: {
          status: "completed",
          passed: true,
          score: 95,
          total_errors: 0,
          total_warnings: 1,
        },
      },
    };

    const html = renderToStaticMarkup(
      <JobDetails job={job} />
    );

    expect(html).toContain("12,000");
    expect(html).toContain("$0.1100");
    expect(html).toContain("Passed");
    expect(html).toContain("index.html");
    expect(html).toContain("Website generated successfully");
  });

  it("renders a failed job", () => {
    const job = {
      operation: "generate",
      status: "failed",
      error: "Input token budget exceeded",
    };

    const html = renderToStaticMarkup(
      <JobDetails job={job} />
    );

    expect(html).toContain("failed");
    expect(html).toContain("Input token budget exceeded");
  });
});