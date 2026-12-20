import { useEffect, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BadgeCheck,
  CircleDot,
  FileText,
  FlaskConical,
  Layers3,
  ListChecks,
  Plus,
  Radar,
  RefreshCw,
  ScanLine,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  Target as TargetIcon,
  Wrench,
} from "lucide-react";
import { api, type Analytics, type Assessment, type Role, type Target, type Finding } from "../api/client";
import { ExposureMap } from "./ExposureMap";
import type { Screen } from "./WorkspaceShell";

import { open, fixed, verified, score, emptyRecords, type RecordsState } from "./records";
import { FrequencyChart } from "./FrequencyChart";
import { FindingTable, SearchField, matches } from "./FindingTable";
type Props = {
  workspace: string;
  targets: Target[];
  assessments: Assessment[];
  role: Role;
  createTarget: () => void;
  openAssessments: number;
  go: (screen: Screen) => void;
  revision?: number;
  records?: RecordsState;
  inspect?: (f: Finding) => void;
  reportCount?: number;
  inventory?: "loading" | "ready" | "unavailable";
};
const date = new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" });

export function DashboardView({
  workspace,
  targets,
  assessments,
  role,
  createTarget,
  openAssessments,
  go,
  revision,
  records = emptyRecords,
  inspect,
  reportCount,
  inventory = "ready",
}: Props) {
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState("");
  const [refreshKey, refresh] = useState(0);
  useEffect(() => {
    let active = true;
    setData(null);
    setError("");
    api<Analytics>(`/workspaces/${workspace}/analytics`)
      .then((value) => {
        if (active) setData(value);
      })
      .catch((e) => {
        if (active) setError((e instanceof Error && e.message) || "Analytics unavailable.");
      });
    return () => {
      active = false;
    };
  }, [workspace, refreshKey, revision]);

  const [filter, setFilter] = useState("All");
  const [query, setQuery] = useState("");
  const ready = inventory === "ready" && !records.loading && !records.failed.length;
  const items = records.items;
  const active = items.filter(open);
  const resolved = items.filter(verified);
  const queue = active.filter((f) => ["critical", "high"].includes(f.severity)).slice(0, 2);
  const group = items.filter((f) => filter === "All" || filter.toLowerCase() === f.severity);
  const priority = active.filter((f) => matches(f, query)).slice(0, 6);
  const show = (f: Finding) => (inspect ? inspect(f) : go("findings"));
  const reload = () => {
    records.refresh();
    refresh((n) => n + 1);
  };
  const counts = [
    [ShieldAlert, "Open Findings", ready ? active.length : null],
    [ShieldCheck, "Fixes Validated", ready ? resolved.length : null],
    [
      TargetIcon,
      "Scoped Targets",
      inventory === "ready" ? targets.filter((t) => t.authorized_scope.length > 0).length : null,
    ],
  ] as const;
  const workflow = [
    [TargetIcon, "Register Target", "targets", inventory === "ready" ? targets.length : null, "targets"],
    [
      ScanLine,
      "Assess (ZAP)",
      "assessments",
      inventory === "ready" ? assessments.length : null,
      "assessments",
    ],
    [ListChecks, "Review Findings", "findings", ready ? items.length : null, "findings"],
    [Sparkles, "AI Analysis", "assistant", ready ? active.length : null, "open findings"],
    [BadgeCheck, "Validate Fixes", "validation", ready ? resolved.length : null, "verified"],
    [FileText, "Generate Report", "reports", reportCount, "editions"],
  ] as const;
  return (
    <>
      <header className="greeting">
        <div>
          <div className="scope-tag">
            <ShieldCheck size={14} />
            Authorized Scope <i /> OWASP ZAP + Gemini AI
          </div>
          <h1>
            Welcome in, <span>Analyst</span>
          </h1>
          <p>Review exposure, prioritize findings and verify fixes across your workspace.</p>
        </div>
        <div className="kpis">
          {counts.map(([Icon, label, value]) => (
            <div key={label}>
              <span>
                <Icon size={19} />
              </span>
              <strong>{value?.toLocaleString() ?? "—"}</strong>
              <small>{label}</small>
            </div>
          ))}
        </div>
      </header>
      {error && (
        <section className="data-error-panel">
          <h2>Workspace metrics could not be loaded</h2>
          <p role="alert">{error}</p>
          <button className="secondary-button" onClick={reload}>
            Retry
          </button>
        </section>
      )}
      {!data && !error && <p role="status">Loading exposure metrics…</p>}
      <div className="bento">
        <section className="card-soft summary">
          <div className="panel-header">
            <h2>Summary</h2>
            <button
              className="icon-button"
              aria-label="Refresh analytics"
              title="Refresh analytics"
              disabled={!data && !error}
              onClick={reload}
            >
              <RefreshCw size={15} />
            </button>
          </div>
          <div className="segments" aria-label="Summary severity" role="group">
            {["All", "Critical", "High"].map((v) => (
              <button key={v} aria-pressed={filter === v} onClick={() => setFilter(v)}>
                {v}
              </button>
            ))}
          </div>
          <div className="metrics" aria-live="polite">
            {(
              [
                [CircleDot, "Active Exposure", open],
                [Wrench, "Patched / Fixed", fixed],
                [BadgeCheck, "Verified Resolved", verified],
              ] as const
            ).map(([Icon, label, test]) => (
              <div key={label}>
                <Icon size={17} />
                {label}
                <b>{ready ? group.filter(test).length : "—"}</b>
              </div>
            ))}
          </div>
          <div className="stack-line">
            <Layers3 size={15} />
            {inventory === "ready"
              ? `${openAssessments} open assessment${openAssessments === 1 ? "" : "s"}`
              : inventory === "loading"
                ? "Loading assessments…"
                : "Assessment history unavailable."}
          </div>
        </section>
        <FrequencyChart items={ready ? items : null} />
        <section className="spotlight">
          <div className="panel-header">
            <h2>AI Remediation Queue</h2>
            <span>
              <Sparkles size={13} />
              Gemini
            </span>
          </div>
          <div className="stack">
            {ready && queue.length ? (
              queue.map((f) => (
                <button key={f.id} className="slip" onClick={() => show(f)}>
                  <span>
                    <b>{f.severity}</b>
                    <code>CVSS {score(f)}</code>
                    <ArrowUpRight size={15} />
                  </span>
                  <strong>{f.title}</strong>
                  <code>{f.affected_endpoint}</code>
                </button>
              ))
            ) : (
              <div className="stack-empty">
                <Radar size={52} strokeWidth={1.2} />
                <strong>
                  {ready ? "Queue clear" : records.loading ? "Loading queue…" : "Queue unavailable"}
                </strong>
                {ready && <span>No open critical or high findings.</span>}
              </div>
            )}
          </div>
          <button className="launch" onClick={() => go("training")}>
            <FlaskConical size={16} />
            Launch VulnArena Lab
            <ArrowUpRight size={16} />
          </button>
        </section>
      </div>
      <nav className="steps" aria-label="Core workflow">
        {workflow.map(([Icon, title, route, count, label], i) => (
          <button className="card-soft" key={route} onClick={() => go(route)}>
            <span>
              <Icon size={18} />
              <code>0{i + 1}</code>
            </span>
            <strong>{title}</strong>
            <small>
              {count ?? "—"} {label}
            </small>
          </button>
        ))}
      </nav>
      <section className="card-soft priorities">
        <div className="panel-header">
          <h2>Priority Findings</h2>
          <SearchField
            label="Search findings"
            placeholder="Search findings…"
            value={query}
            change={setQuery}
          />
          <button className="quiet-action" onClick={() => go("findings")}>
            View all <ArrowRight size={14} />
          </button>
        </div>
        {!ready ? (
          <p>{records.loading ? "Loading findings…" : "Finding data unavailable."}</p>
        ) : priority.length ? (
          <FindingTable items={priority} assessments={assessments} inspect={show} compact />
        ) : (
          <p>
            {query
              ? "No matches in open findings."
              : items.length
                ? "No open findings."
                : "Open an assessment and import a ZAP report to see findings here."}
          </p>
        )}
      </section>
      {data && (
        <ExposureMap data={data} openAnalytics={() => go("analytics")} openFindings={() => go("findings")} />
      )}
      <section className="card-soft recent">
        <div className="panel-heading">
          <h2>Recent assessments</h2>
          <button className="quiet-action" onClick={() => go("assessments")}>
            All assessments <ArrowRight size={14} />
          </button>
        </div>
        {inventory === "ready" &&
          (assessments.length ? (
            assessments.slice(0, 5).map((a) => (
              <div className="recent-item" key={a.id}>
                <div>
                  <strong>{a.scope.origin}</strong>
                  <small>{a.purpose}</small>
                </div>
                <code>
                  {a.scope.method} {a.scope.path}
                </code>
                <span className={a.closed_at ? "status-pill closed" : "status-pill active"}>
                  {a.closed_at ? "Closed" : "Open"}
                </span>
                <time>{date.format(new Date(a.created_at))}</time>
              </div>
            ))
          ) : (
            <p className="compact-empty">No assessments recorded yet.</p>
          ))}
        <div className="row-actions">
          {role === "owner" && (
            <button className="secondary-button" onClick={createTarget}>
              <Plus size={15} />
              Add target
            </button>
          )}
          {role !== "viewer" && (
            <>
              <button className="secondary-button" onClick={() => go("targets")}>
                Start assessment <ArrowUpRight size={14} />
              </button>
              <button className="secondary-button" onClick={() => go("reports")}>
                Generate report
              </button>
            </>
          )}
        </div>
      </section>
    </>
  );
}
