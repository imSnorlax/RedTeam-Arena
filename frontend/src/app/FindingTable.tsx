import { ArrowUpRight, Search } from "lucide-react";
import type { Finding, Assessment } from "../api/client";
import { score } from "./records";

export function SearchField({
  label,
  value,
  change,
  placeholder,
}: {
  label: string;
  value: string;
  change: (v: string) => void;
  placeholder?: string;
}) {
  return (
    <div className="search-box">
      <Search size={15} />
      <input
        type="search"
        aria-label={label}
        placeholder={placeholder ?? label}
        value={value}
        onChange={(e) => change(e.target.value)}
      />
    </div>
  );
}
export function matches(f: Finding, query: string) {
  return [f.title, f.description, f.affected_endpoint, f.owasp_category, f.cwe, f.severity]
    .join(" ")
    .toLowerCase()
    .includes(query.trim().toLowerCase());
}
export function Severity({ value }: { value: string }) {
  return <span className={`status-pill ${value}`}>{value.replaceAll("_", " ")}</span>;
}
export function FindingTable({
  items,
  assessments,
  inspect,
  ledger = false,
  compact = false,
}: {
  items: Finding[];
  assessments: Assessment[];
  inspect: (f: Finding) => void;
  ledger?: boolean;
  compact?: boolean;
}) {
  const scopes = new Map(assessments.map((a) => [a.id, a.scope]));
  return (
    <div className="triage">
      <div className="triage-row labels">
        <span>Severity</span>
        <span>Finding</span>
        <span>Endpoint</span>
        <span>CVSS</span>
        <span>Status</span>
        <span>Action</span>
      </div>
      {items.map((f) => (
        <button className="triage-row" key={f.id} onClick={() => inspect(f)}>
          <Severity value={f.severity} />
          <span className="finding-title">
            <strong>{f.title}</strong>
            {!compact && (
              <small>
                {[f.owasp_category, f.cwe, f.evidence[0]?.source].filter(Boolean).join(" · ") ||
                  "Unclassified"}
              </small>
            )}
          </span>
          <code className="endpoint">
            <b>{scopes.get(f.assessment_id)?.method}</b> {f.affected_endpoint}
          </code>
          <code className="score">{score(f)}</code>
          <span className="finding-state">
            <Severity value={f.remediation_status} />
            {!compact && <small>{f.verification_status.replaceAll("_", " ")}</small>}
          </span>
          <span className="small-action">
            {ledger ? "Validate" : "Inspect"}
            <ArrowUpRight size={14} />
          </span>
        </button>
      ))}
    </div>
  );
}
