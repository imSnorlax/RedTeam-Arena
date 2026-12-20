import { AnalysisTerminal, useGeminiRun } from "./AnalysisTerminal";
import { findingPath } from "./records";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Activity, FlaskConical, LoaderCircle, RefreshCw, ShieldCheck } from "lucide-react";
import { Dialog } from "./Dialog";
import {
  api,
  type Assessment,
  type Finding,
  type Role,
  type Target,
  type TrainingIntegration,
  type TrainingScenario,
  type ZapScan,
} from "../api/client";

const stamp = (date: string) => new Date(date).toISOString();

export function TrainingView({
  workspace,
  targets,
  role,
  onRefresh,
}: {
  workspace: string;
  targets: Target[];
  role: Role;
  onRefresh: () => Promise<void>;
}) {
  const [confirmReset, setConfirmReset] = useState(false);
  const [integrations, setIntegrations] = useState<TrainingIntegration[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [selected, setSelected] = useState("");
  const [scenario, setScenario] = useState<TrainingScenario | null>(null);
  const [path, setPath] = useState("/training/specimens/headers");
  const [job, setJob] = useState<ZapScan | null>(null);
  const [findings, setFindings] = useState<Finding[]>([]);
  const [ai, setAi] = useState<Record<string, unknown> | null>(null);
  const [analysisId, setAnalysisId] = useState("");
  // Configuration is shared by this assessment. Check once for the whole batch.
  const run = useGeminiRun(findings.length ? findingPath(workspace, findings[0]) : "");
  const [busy, setBusy] = useState(false);
  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const rows = await api<TrainingIntegration[]>(`/workspaces/${workspace}/training`);
      setIntegrations(rows);
      setSelected((previous) => previous || rows[0]?.target_id || "");
    } catch (e) {
      setError(e instanceof Error ? e.message : "VulnArena integration is unavailable.");
    } finally {
      setLoading(false);
    }
  }, [workspace]);
  useEffect(() => {
    void refresh();
  }, [refresh]);
  const current = integrations.find((i) => i.target_id === selected);
  const currentTarget = targets.find((t) => t.id === selected);
  useEffect(() => {
    const permitted =
      currentTarget?.authorized_scope.filter((s) => s.method === "GET" && !s.revoked_at).map((s) => s.path) ??
      [];
    setPath((previous) => (permitted.includes(previous) ? previous : (permitted[0] ?? "")));
  }, [currentTarget]);
  useEffect(() => {
    if (!job || !["queued", "running"].includes(job.status)) return;
    const timer = window.setInterval(() => {
      api<ZapScan>(`/workspaces/${workspace}/training/zap-scans/${job.id}`)
        .then(async (next) => {
          setJob(next);
          if (next.status === "complete") {
            window.clearInterval(timer);
            const rows = await api<Finding[]>(
              `/workspaces/${workspace}/assessments/${next.assessment_id}/findings`,
            );
            setFindings(rows);
            setNotice(
              `Passive scan complete. ${next.findings_imported} findings were created or updated from ZAP results.`,
            );
          }
          if (next.status === "failed") window.clearInterval(timer);
        })
        .catch((e) => {
          setError(e instanceof Error ? e.message : "Scan status is unavailable.");
          window.clearInterval(timer);
        });
    }, 1500);
    return () => window.clearInterval(timer);
  }, [job?.id, job?.status, workspace]);
  async function register(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const data = new FormData(e.currentTarget);
    setBusy(true);
    setError("");
    try {
      const validFrom = new Date(String(data.get("valid_from")));
      const validUntil = new Date(String(data.get("valid_until")));
      const paths = [
        ...new Set(
          String(data.get("paths"))
            .split(/\s*,\s*/)
            .map((p) => p.trim()),
        ),
      ];
      if (paths.some((p) => !p.startsWith("/"))) throw new Error("Each authorized path must start with /.");
      const integration = await api<TrainingIntegration>(`/workspaces/${workspace}/training/register`, {
        method: "POST",
        body: {
          target: {
            name: String(data.get("name")),
            base_url: "http://vulnarena.localhost:8765",
            description: "Isolated VulnArena training application",
            environment: "training",
            status: "active",
            authorized_scope: {
              authorization_ref: String(data.get("authorization_ref")),
              valid_from: stamp(validFrom.toISOString()),
              valid_until: stamp(validUntil.toISOString()),
              endpoints: paths.map((p) => ({ method: "GET", path: p })),
            },
          },
        },
      });
      setIntegrations((rows) => [integration, ...rows.filter((x) => x.target_id !== integration.target_id)]);
      setSelected(integration.target_id);
      await onRefresh();
      setNotice("Live VulnArena information and scenario registry were retrieved and stored.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Target registration failed.");
    } finally {
      setBusy(false);
    }
  }
  async function refreshIntegration(action: "check" | "sync") {
    if (!current) return;
    setBusy(true);
    setError("");
    try {
      const next = await api<TrainingIntegration>(
        `/workspaces/${workspace}/training/${current.target_id}/${action}`,
        { method: "POST" },
      );
      setIntegrations((rows) => rows.map((x) => (x.target_id === next.target_id ? next : x)));
      setNotice(action === "check" ? "Connectivity check completed." : "Scenario registry synchronized.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Integration request failed.");
    } finally {
      setBusy(false);
    }
  }
  async function resetTraining() {
    setConfirmReset(false);
    if (!current || current.reset_generation === null) return;
    setBusy(true);
    setError("");
    try {
      const next = await api<TrainingIntegration>(
        `/workspaces/${workspace}/training/${current.target_id}/reset`,
        {
          method: "POST",
          body: {
            expected_generation: current.reset_generation,
            confirmation: "RESET VULNARENA TRAINING DATA",
          },
        },
      );
      setIntegrations((rows) => rows.map((x) => (x.target_id === next.target_id ? next : x)));
      setNotice("VulnArena training environment reset. Its registry status was refreshed.");
    } catch (e) {
      setError(e instanceof Error ? e.message : "Training reset failed.");
    } finally {
      setBusy(false);
    }
  }
  async function showScenario(s: TrainingScenario) {
    if (!current) return;
    setScenario(null);
    try {
      setScenario(
        await api<TrainingScenario>(
          `/workspaces/${workspace}/training/${current.target_id}/scenarios/${encodeURIComponent(s.id)}`,
        ),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Scenario details are unavailable.");
    }
  }
  async function launch() {
    if (!current || !currentTarget || !path) return;
    setBusy(true);
    setError("");
    setJob(null);
    setFindings([]);
    setAnalysisId("");
    setAi(null);
    try {
      const scope = currentTarget.authorized_scope.find(
        (s) => s.method === "GET" && s.path === path && !s.revoked_at,
      );
      if (!scope)
        throw new Error("Add a current GET authorization for this exact path to the training target first.");
      const assessment = await api<Assessment>(
        `/workspaces/${workspace}/targets/${current.target_id}/assessments`,
        {
          method: "POST",
          body: {
            purpose: "Authorized VulnArena passive security assessment",
            method: "GET",
            endpoint_url: currentTarget.base_url + path,
          },
        },
      );
      const scan = await api<ZapScan>(
        `/workspaces/${workspace}/training/assessments/${assessment.id}/zap-scans`,
        { method: "POST", body: { endpoint_url: currentTarget.base_url + path } },
      );
      setJob(scan);
      setNotice(
        "Assessment authorized. ZAP is fetching the single approved URL and processing passive rules.",
      );
      await onRefresh();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Assessment could not be launched.");
    } finally {
      setBusy(false);
    }
  }
  async function analyze(f: Finding) {
    if (!job) return;
    setBusy(true);
    setAnalysisId(f.id);
    setAi(null);
    setError("");
    try {
      const result = await run.send(
        f,
        "Explain the recorded scanner finding, its risk and remediation. Identify evidence gaps and any matching documented VulnArena training scenario. Distinguish scanner evidence from scenario documentation.",
        findingPath(workspace, f),
      );
      if (result) setAi(result.result);
    } finally {
      setBusy(false);
    }
  }
  const roleOwner = role === "owner";
  return (
    <>
      <header className="section-title">
        <div>
          <h1>VulnArena</h1>
          <p>Isolated training environment</p>
        </div>
        <a
          className="secondary-button"
          href="http://vulnarena.localhost:8765/"
          target="_blank"
          rel="noreferrer"
        >
          Launch storefront
        </a>
      </header>
      {confirmReset && (
        <Dialog title="Reset VulnArena" close={() => setConfirmReset(false)}>
          <p>
            Reset the isolated VulnArena training data to its original state? This clears training data inside
            VulnArena.
          </p>
          <div className="dialog-actions">
            <button className="secondary-button" onClick={() => setConfirmReset(false)}>
              Cancel
            </button>
            <button className="secondary-button danger-button" onClick={resetTraining}>
              Reset training data
            </button>
          </div>
        </Dialog>
      )}
      {error && (
        <div role="alert" className="form-notice error">
          {error}
        </div>
      )}
      {notice && (
        <div role="status" className="form-notice success">
          {notice}
        </div>
      )}
      {loading ? (
        <p role="status">Loading live integration records…</p>
      ) : (
        <>
          {!integrations.length && roleOwner && (
            <section className="training-section">
              <h2>Register VulnArena as a training target</h2>
              <p>
                Registration reads the application and scenarios from the authenticated internal VulnArena
                API. Enter only paths approved for this training exercise.
              </p>
              <form className="workflow-form" onSubmit={register}>
                <label>
                  Target name
                  <input name="name" defaultValue="VulnArena local training" required maxLength={120} />
                </label>
                <label>
                  Authorized GET paths (comma separated)
                  <input name="paths" defaultValue="/training/specimens/headers" required />
                  <small>Each path has its own grant. ZAP requests only the selected path.</small>
                </label>
                <label>
                  Authorization reference
                  <input
                    name="authorization_ref"
                    defaultValue="Local isolated training authorization"
                    required
                    maxLength={200}
                  />
                </label>
                <div className="form-pair">
                  <label>
                    Valid from
                    <input
                      name="valid_from"
                      type="datetime-local"
                      required
                      defaultValue={new Date(Date.now() - 60000).toISOString().slice(0, 16)}
                    />
                  </label>
                  <label>
                    Valid until
                    <input
                      name="valid_until"
                      type="datetime-local"
                      required
                      defaultValue={new Date(Date.now() + 86400000).toISOString().slice(0, 16)}
                    />
                  </label>
                </div>
                <button className="primary-button" disabled={busy}>
                  {busy ? <LoaderCircle className="spin" /> : <FlaskConical size={16} />} Register from live
                  registry
                </button>
              </form>
            </section>
          )}
          {!integrations.length && !roleOwner && (
            <section className="training-section">
              <h2>No training integration is registered</h2>
              <p>Ask a workspace owner to register VulnArena and approve its GET paths.</p>
            </section>
          )}
          {integrations.length > 0 && (
            <>
              <div className="toolbar">
                <label>
                  Training target
                  <select
                    aria-label="Training target"
                    value={selected}
                    onChange={(e) => {
                      setSelected(e.target.value);
                      setScenario(null);
                    }}
                  >
                    {integrations.map((i) => (
                      <option key={i.target_id} value={i.target_id}>
                        {String(i.application.name ?? "VulnArena")} · {i.status}
                      </option>
                    ))}
                  </select>
                </label>
                <button
                  className="secondary-button"
                  disabled={busy || !current}
                  onClick={() => void refreshIntegration("check")}
                >
                  <Activity size={15} /> Check connection
                </button>
                {roleOwner && (
                  <button
                    className="secondary-button"
                    disabled={busy || !current}
                    onClick={() => void refreshIntegration("sync")}
                  >
                    <RefreshCw size={15} /> Sync scenarios
                  </button>
                )}
                {roleOwner && current?.reset_generation !== null && current && (
                  <button
                    className="secondary-button danger-button"
                    disabled={busy}
                    onClick={() => setConfirmReset(true)}
                  >
                    <RefreshCw size={15} /> Reset lab data
                  </button>
                )}
              </div>
              {current && (
                <section className="training-section">
                  <span className={`status-pill ${current.status}`}>
                    <i />
                    {current.status}
                  </span>
                  <h2>
                    {String(current.application.name ?? "VulnArena")} · v
                    {String(current.application.version ?? "unknown")}
                  </h2>
                  <p>
                    {current.scenario_count} live scenarios · Checked{" "}
                    {current.last_checked_at ? new Date(current.last_checked_at).toLocaleString() : "never"} ·
                    Synced{" "}
                    {current.last_synced_at ? new Date(current.last_synced_at).toLocaleString() : "never"}
                  </p>
                  {current.last_error && <p role="alert">{current.last_error}</p>}
                  <div className="metadata">
                    <code>
                      Port · {currentTarget ? new URL(currentTarget.base_url).port || "default" : "—"}
                    </code>
                    <code>Uptime · {String(current.application.uptime ?? "Unavailable")}</code>
                    <span>Start and stop via Docker Compose</span>
                  </div>
                  <div className="scenario-list">
                    {current.scenarios.map((s) => (
                      <button className="scenario-row" key={s.id} onClick={() => void showScenario(s)}>
                        <small>
                          {s.id} · {s.mode}
                        </small>
                        <strong>{s.title}</strong>
                        <span className="metadata">
                          {s.difficulty != null && <span>{String(s.difficulty)}</span>}
                          {Array.isArray(s.tags) &&
                            s.tags.map((tag) => <span key={String(tag)}>{String(tag)}</span>)}
                        </span>
                        <span>View details</span>
                      </button>
                    ))}
                  </div>
                </section>
              )}
              {scenario && (
                <section className="training-section">
                  <h2>
                    {scenario.id} · {scenario.title}
                  </h2>
                  <pre className="training-metadata">{JSON.stringify(scenario, null, 2)}</pre>
                </section>
              )}
              <section className="training-section">
                <h2>Launch authorized passive assessment</h2>
                {!currentTarget ? (
                  <p>
                    Training target record is unavailable in this workspace; refresh targets after
                    registration.
                  </p>
                ) : (
                  <>
                    <label>
                      Authorized endpoint
                      <select
                        aria-label="Authorized endpoint"
                        value={path}
                        onChange={(e) => setPath(e.target.value)}
                      >
                        {currentTarget.authorized_scope
                          .filter((s) => s.method === "GET" && !s.revoked_at)
                          .map((s) => (
                            <option key={s.id} value={s.path}>
                              {s.path}
                            </option>
                          ))}
                      </select>
                    </label>
                    <p>
                      Only one explicitly scoped GET request is sent through ZAP. Spidering and active
                      scanning are disabled.
                    </p>
                    <button
                      className="primary-button"
                      disabled={
                        role === "viewer" ||
                        busy ||
                        current?.status !== "ready" ||
                        !currentTarget.authorized_scope.some(
                          (s) => s.method === "GET" && s.path === path && !s.revoked_at,
                        )
                      }
                      onClick={() => void launch()}
                    >
                      {busy ? <LoaderCircle className="spin" /> : <ShieldCheck size={16} />} Create assessment
                      and run passive scan
                    </button>
                  </>
                )}
                {job && (
                  <div role="status" className="scan-status">
                    <b>ZAP scan: {job.status}</b> · <code>{job.id}</code> ·{" "}
                    {job.zap_version ?? "Waiting for scanner"}
                    {job.error_message && <p role="alert">{job.error_message}</p>}
                    {["queued", "running"].includes(job.status) && (
                      <p>Waiting for passive scan queue to drain…</p>
                    )}
                  </div>
                )}
              </section>
              {findings.length > 0 && (
                <section className="training-section">
                  <h2>Imported scanner findings</h2>
                  {!analysisId && <AnalysisTerminal run={run} />}
                  {findings.map((f) => (
                    <article className="finding-card" key={f.id}>
                      <span className={`status-pill ${f.severity}`}>{f.severity}</span>
                      <h3>{f.title}</h3>
                      <p>{f.description}</p>
                      <p>
                        {f.affected_endpoint} · CWE {f.cwe ?? "not mapped"}
                      </p>
                      <details>
                        <summary>Recorded evidence</summary>
                        {f.evidence.map((ev) => (
                          <blockquote key={ev.id}>{ev.excerpt}</blockquote>
                        ))}
                      </details>
                      <button
                        className="secondary-button"
                        disabled={role === "viewer" || busy || !run.canSend}
                        onClick={() => void analyze(f)}
                      >
                        {analysisId === f.id && run.sending ? "Analyzing…" : "Analyze with Gemini"}
                      </button>
                      {analysisId === f.id && <AnalysisTerminal run={run} />}
                    </article>
                  ))}
                </section>
              )}
              {ai && (
                <section className="training-section">
                  <h2>Gemini analysis · human review required</h2>
                  <strong>{findings.find((f) => f.id === analysisId)?.title}</strong>
                  <p>{String(ai.summary ?? "")}</p>
                  <h3>Technical explanation</h3>
                  <p>{String(ai.technical_explanation ?? "")}</p>
                  <h3>Risk and impact</h3>
                  <p>
                    {String(ai.risk_assessment ?? "")} {String(ai.security_impact ?? "")}
                  </p>
                  <h3>Remediation</h3>
                  <ul>
                    {Array.isArray(ai.suggested_remediation)
                      ? ai.suggested_remediation.map((x, i) => <li key={i}>{String(x)}</li>)
                      : null}
                  </ul>
                  <h3>Evidence gaps</h3>
                  <ul>
                    {Array.isArray(ai.missing_evidence) ? (
                      ai.missing_evidence.map((x, i) => <li key={i}>{String(x)}</li>)
                    ) : (
                      <li>No missing-evidence data returned.</li>
                    )}
                  </ul>
                  <p>
                    Confidence: {String(ai.confidence_level ?? "unknown")}. Scenario matching is contextual
                    documentation, not proof of this finding.
                  </p>
                </section>
              )}
            </>
          )}
        </>
      )}
    </>
  );
}
