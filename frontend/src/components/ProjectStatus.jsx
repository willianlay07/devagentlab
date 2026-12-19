const STATUS_CONFIG = {
  draft: {
    label: "Draft",
    className: "bg-app-muted/10 text-app-muted",
  },
  ready: {
    label: "Ready",
    className: "bg-app-success/10 text-app-success",
  },
  needs_review: {
    label: "Needs Review",
    className: "bg-app-warning/10 text-app-warning",
  },
};

export default function ProjectStatus({ status }) {
  const config = STATUS_CONFIG[status] ?? {
    label: "Unknown",
    className: "bg-app-muted/10 text-app-muted",
  };

  return (
    <span
      className={`inline-flex whitespace-nowrap rounded-full px-2.5 py-1 text-xs font-medium ${config.className}`}
    >
      {config.label}
    </span>
  );
}