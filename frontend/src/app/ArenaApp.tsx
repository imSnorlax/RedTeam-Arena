import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";
import {
  Activity,
  ArrowRight,
  Check,
  CircleAlert,
  ExternalLink,
  LoaderCircle,
  LockKeyhole,
  Plus,
  ShieldCheck,
  X,
} from "lucide-react";
import {
  api,
  ApiError,
  saveToken,
  savedToken,
  type Assessment,
  type Page,
  type Profile,
  type Role,
  type Target,
  type Finding,
  type Analytics,
  type ReportEdition,
} from "../api/client";
import { TrainingView } from "./TrainingView";
import { DashboardView } from "./DashboardView";
import { AssistantView } from "./AssistantView";
import { UnavailableView } from "./UnavailableView";

import { Brand, WorkspaceShell, type Screen } from "./WorkspaceShell";

import { TargetsView, AssessmentsView } from "./Inventory";
import { FindingsView } from "./FindingsView";
import { Dialog } from "./Dialog";
import { Inspector } from "./Inspector";
import { ReportsView } from "./ReportsView";
import { useFindings } from "./records";

async function inventoryPages<T>(path: string) {
  const first = await api<Page<T>>(path + "?limit=100");
  const rows = [...first.items];
  while (rows.length < first.total) {
    const page = await api<Page<T>>(path + "?limit=100&offset=" + rows.length);
    if (!page.items.length) break;
    rows.push(...page.items);
  }
  return rows;
}
type Notice = { tone: "error" | "success"; text: string } | null;

function humanDate(value: string) {
  return new Intl.DateTimeFormat(undefined, { month: "short", day: "numeric", year: "numeric" }).format(
    new Date(value),
  );
}
function Label({ children }: { children: ReactNode }) {
  return <span className="field-label">{children}</span>;
}

export function ArenaApp() {
  const [profile, setProfile] = useState<Profile | null>(null);
  const [workspace, setWorkspace] = useState("");
  const [screen, setScreen] = useState<Screen>("overview");
  const [targets, setTargets] = useState<Target[]>([]);
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [busy, setBusy] = useState(true);
  const [inventory, setInventory] = useState<"loading" | "ready" | "unavailable">("loading");
  const [login, setLogin] = useState(true);
  const [notice, setNotice] = useState<Notice>(null);
  const [dialog, setDialog] = useState<"target" | "assessment" | null>(null);
  const [search, setSearch] = useState("");
  const [detailTarget, setDetailTarget] = useState<Target | null>(null);

  const load = useCallback(async (id: string) => {
    setBusy(true);
    setInventory("loading");
    try {
      const [targetPage, assessmentPage] = await Promise.all([
        inventoryPages<Target>(`/workspaces/${id}/targets`),
        inventoryPages<Assessment>(`/workspaces/${id}/assessments`),
      ]);
      setTargets(targetPage);
      setAssessments(assessmentPage.sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at)));
      setNotice(null);
      setInventory("ready");
    } catch (error) {
      setInventory("unavailable");
      if (error instanceof Error) setNotice({ tone: "error", text: error.message });
    } finally {
      setBusy(false);
    }
  }, []);

  const restore = useCallback(async () => {
    if (!savedToken()) {
      setProfile(null);
      setBusy(false);
      return;
    }
    try {
      const current = await api<Profile>("/me");
      setProfile(current);
      const id = current.workspaces[0]?.workspace_id;
      if (id) {
        setWorkspace(id);
        await load(id);
      } else setBusy(false);
    } catch (error) {
      if (error instanceof ApiError && error.status === 401) saveToken(null);
      setNotice({
        tone: "error",
        text: error instanceof Error ? error.message : "Could not restore your session. Refresh to retry.",
      });
      setProfile(null);
      setBusy(false);
    }
  }, [load]);
  useEffect(() => {
    void restore();
  }, [restore]);

  const selected = profile?.workspaces.find((w) => w.workspace_id === workspace) ?? profile?.workspaces[0];
  const activeTargets = targets.filter((t) => t.status !== "archived");
  const openAssessments = assessments.filter((a) => !a.closed_at);
  const visibleTargets = useMemo(
    () =>
      activeTargets.filter((t) =>
        `${t.name} ${t.base_url} ${t.environment}`.toLowerCase().includes(search.toLowerCase()),
      ),
    [activeTargets, search],
  );
  const [inspected, inspect] = useState<Finding | null>(null);
  const [archive, setArchive] = useState<Target | null>(null);
  const [revision, refreshView] = useState(0);
  const [reportCount, setReportCount] = useState<number>();
  const needsRecords = ["overview", "targets", "assessments", "findings", "validation", "reports"].includes(
    screen,
  );
  const records = useFindings(workspace, assessments, needsRecords && inventory === "ready");
  useEffect(() => {
    if (!workspace || screen !== "overview" || inventory !== "ready") return;
    let active = true;
    setReportCount(undefined);
    api<ReportEdition[]>(`/workspaces/${workspace}/reports`)
      .then((rows) => {
        if (active) setReportCount(rows.length);
      })
      .catch(() => {
        if (active) setReportCount(undefined);
      });
    return () => {
      active = false;
    };
  }, [screen, inventory, workspace]);
  function refreshRecords() {
    records.refresh();
    refreshView((n) => n + 1);
  }
  async function authenticate(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    const data = new FormData(event.currentTarget);
    try {
      const credentials = { email: String(data.get("email")), password: String(data.get("password")) };
      if (login) {
        const session = await api<{ access_token: string }>("/auth/login", {
          method: "POST",
          auth: false,
          body: credentials,
        });
        saveToken(session.access_token);
        await restore();
      } else {
        await api<Profile>("/auth/register", { method: "POST", auth: false, body: credentials });
        const session = await api<{ access_token: string }>("/auth/login", {
          method: "POST",
          auth: false,
          body: credentials,
        });
        saveToken(session.access_token);
        await restore();
      }
    } catch (error) {
      if (error instanceof Error) setNotice({ tone: "error", text: error.message });
      setBusy(false);
    }
  }

  async function signOut() {
    try {
      await api("/auth/logout", { method: "POST" });
    } catch {}
    saveToken(null);
    setProfile(null);
    setScreen("overview");
    setSearch("");
    setWorkspace("");
    setDetailTarget(null);
    setInventory("loading");
    setTargets([]);
    setAssessments([]);
    setNotice(null);
  }
  async function archiveTarget(target: Target) {
    setArchive(null);
    try {
      await api(`/workspaces/${workspace}/targets/${target.id}`, { method: "DELETE" });
      await load(workspace);
      setNotice({ tone: "success", text: "Target archived. Its assessment history is preserved." });
    } catch (error) {
      if (error instanceof Error) setNotice({ tone: "error", text: error.message });
    }
  }
  async function closeAssessment(item: Assessment) {
    try {
      await api(`/workspaces/${workspace}/assessments/${item.id}/closure`, { method: "PUT" });
      await load(workspace);
      setNotice({ tone: "success", text: "Assessment closed and added to history." });
    } catch (error) {
      if (error instanceof Error) setNotice({ tone: "error", text: error.message });
    }
  }

  if (busy && !profile) return <LoadingScreen />;
  if (!profile)
    return (
      <SignIn
        login={login}
        setLogin={setLogin}
        onSubmit={authenticate}
        busy={busy}
        notice={notice}
        clear={() => setNotice(null)}
      />
    );
  const go = (next: Screen) => {
    setScreen(next);
    setSearch("");
    window.scrollTo({ top: 0 });
  };
  return (
    <WorkspaceShell
      createTarget={() => setDialog("target")}
      screen={screen}
      email={profile.email}
      role={selected?.role ?? "viewer"}
      navigate={go}
      signOut={signOut}
    >
      {notice && <NoticeBar notice={notice} dismiss={() => setNotice(null)} />}
      <div className="content-wrap">
        {inventory === "unavailable" && (
          <button className="secondary-button" onClick={() => load(workspace)}>
            Retry workspace data
          </button>
        )}
        {needsRecords && records.failed.length > 0 && (
          <div className="form-notice error" role="alert">
            Finding data is incomplete for {records.failed.length} assessment(s).
            <button className="small-action" onClick={records.refresh}>
              Retry
            </button>
          </div>
        )}
        {screen === "overview" && (
          <DashboardView
            reportCount={reportCount}
            records={records}
            inspect={inspect}
            revision={revision}
            workspace={workspace}
            inventory={inventory}
            targets={activeTargets}
            assessments={assessments}
            role={selected?.role ?? "viewer"}
            openAssessments={openAssessments.length}
            go={go}
            createTarget={() => setDialog("target")}
          />
        )}
        {screen === "targets" && (
          <TargetsView
            records={records}
            assessments={assessments}
            targets={visibleTargets}
            count={activeTargets.length}
            search={search}
            setSearch={setSearch}
            create={() => setDialog("target")}
            details={(target) => {
              setDetailTarget(target);
              go("target-detail");
            }}
            openAssessment={(target) => {
              setDialog("assessment");
              sessionStorage.setItem("draft_target", target.id);
            }}
            archive={setArchive}
            role={selected?.role ?? "viewer"}
          />
        )}
        {screen === "target-detail" && detailTarget && (
          <TargetDetailsView
            target={detailTarget}
            canAssess={selected?.role !== "viewer"}
            back={() => go("targets")}
            assess={() => {
              sessionStorage.setItem("draft_target", detailTarget.id);
              setDialog("assessment");
            }}
          />
        )}
        {screen === "assessments" && (
          <AssessmentsView
            workspace={workspace}
            records={records}
            assessments={assessments}
            search={search}
            setSearch={setSearch}
            close={closeAssessment}
            role={selected?.role ?? "viewer"}
            onEnumDone={refreshRecords}
            onViewFindings={() => go("findings")}
          />
        )}
        {(screen === "findings" || screen === "validation") && (
          <FindingsView
            inspect={inspect}
            records={records}
            assessments={assessments}
            role={selected?.role ?? "viewer"}
            validationMode={screen === "validation"}
            onCompare={() => go("compare")}
          />
        )}
        {screen === "compare" && <CompareView workspace={workspace} assessments={assessments} />}
        {screen === "reports" && (
          <ReportsView
            records={records}
            workspace={workspace}
            assessments={assessments}
            role={selected?.role ?? "viewer"}
          />
        )}
        {screen === "analytics" && <AnalyticsView key={revision} workspace={workspace} />}
        {screen === "training" && (
          <TrainingView
            workspace={workspace}
            targets={targets}
            role={selected?.role ?? "viewer"}
            onRefresh={() => load(workspace)}
          />
        )}
        {screen === "assistant" && (
          <AssistantView
            key={revision}
            workspace={workspace}
            assessments={assessments}
            role={selected?.role ?? "viewer"}
          />
        )}
        {screen === "attack-paths" && (
          <UnavailableView
            title="Attack Paths"
            text="Path correlation is unavailable. Review individual findings in Findings."
          />
        )}
        {screen === "settings" && (
          <SettingsView profile={profile} role={selected?.role ?? "viewer"} go={(value) => go(value)} />
        )}
      </div>
      {archive && (
        <Dialog title="Archive target" close={() => setArchive(null)}>
          <p>Archive {archive.name}? Its existing assessments will stay in history.</p>
          <div className="dialog-actions">
            <button className="secondary-button" onClick={() => setArchive(null)}>
              Cancel
            </button>
            <button className="secondary-button danger-button" onClick={() => archiveTarget(archive)}>
              Archive
            </button>
          </div>
        </Dialog>
      )}
      {inspected && (
        <Inspector
          key={inspected.id}
          item={inspected}
          workspace={workspace}
          assessment={assessments.find((a) => a.id === inspected.assessment_id)}
          role={selected?.role ?? "viewer"}
          close={() => inspect(null)}
          validation={screen === "validation"}
          refresh={refreshRecords}
        />
      )}
      {dialog && (
        <Dialog
          title={dialog === "target" ? "Register authorized target" : "Open assessment"}
          close={() => setDialog(null)}
        >
          <TargetForm
            cancel={() => setDialog(null)}
            workspace={workspace}
            targets={targets}
            initialTarget={sessionStorage.getItem("draft_target")}
            mode={dialog}
            done={async () => {
              setDialog(null);
              sessionStorage.removeItem("draft_target");
              await load(workspace);
              go(dialog === "target" ? "targets" : "assessments");
              setNotice({
                tone: "success",
                text:
                  dialog === "target"
                    ? "Target and authorization recorded."
                    : "Assessment opened within the authorized scope.",
              });
            }}
          />
        </Dialog>
      )}
    </WorkspaceShell>
  );
}

function SettingsView({ profile, role, go }: { profile: Profile; role: Role; go: (value: Screen) => void }) {
  return (
    <>
      <SectionTitle
        title="Settings"
        description="Account and integration information currently available to this workspace."
      />
      <div className="settings-grid">
        <section className="panel settings-section">
          <h2>Signed-in profile</h2>
          <div className="settings-row">
            <span>Email</span>
            <strong>{profile.email}</strong>
          </div>
          <div className="settings-row">
            <span>Workspace role</span>
            <strong>{role}</strong>
          </div>
          <div className="settings-row">
            <span>Session storage</span>
            <strong>Browser session</strong>
          </div>
          <p className="muted-note">
            Profile editing and multi-factor authentication are not available in the current API.
          </p>
        </section>
        <section className="panel settings-section">
          <h2>Connected services</h2>
          <div className="settings-row">
            <span>VulnArena registry</span>
            <button className="quiet-action" onClick={() => go("training")}>
              View integration <ArrowRight size={14} />
            </button>
          </div>
          <div className="settings-row">
            <span>Gemini assistant</span>
            <button className="quiet-action" onClick={() => go("assistant")}>
              Open assistant <ArrowRight size={14} />
            </button>
          </div>
          <p className="muted-note">
            Integration secrets are held by the backend and are never displayed here. Provider configuration
            details are available only after selecting a finding in the assistant.
          </p>
        </section>
      </div>
    </>
  );
}

function LoadingScreen() {
  return (
    <div className="loading-screen" role="status">
      <LoaderCircle className="spin" size={18} />
      Connecting to Arena…
    </div>
  );
}
function SignIn({
  login,
  setLogin,
  onSubmit,
  busy,
  notice,
  clear,
}: {
  login: boolean;
  setLogin: (v: boolean) => void;
  onSubmit: (e: FormEvent<HTMLFormElement>) => void;
  busy: boolean;
  notice: Notice;
  clear: () => void;
}) {
  return (
    <main className="auth-page">
      <section className="auth-form-side">
        <Brand />
        <div className="auth-card">
          <div className="auth-heading">
            <h1>{login ? "Sign in" : "Create your workspace"}</h1>
            <p>{login ? "Access your assessment workspace." : "Use your work email to get started."}</p>
          </div>
          {notice && (
            <div className={`form-notice ${notice.tone}`} role="alert">
              <CircleAlert size={16} />
              <span>{notice.text}</span>
              <button onClick={clear} aria-label="Dismiss">
                <X size={14} />
              </button>
            </div>
          )}
          <form className="auth-form" onSubmit={onSubmit}>
            <label>
              <Label>Work email</Label>
              <input
                name="email"
                type="email"
                placeholder="you@organization.com"
                autoComplete="email"
                required
              />
            </label>
            <label>
              <div className="password-label">
                <Label>Password</Label>
                {!login && <small>At least 12 characters</small>}
              </div>
              <input
                name="password"
                type="password"
                placeholder="Enter your password"
                autoComplete={login ? "current-password" : "new-password"}
                minLength={12}
                maxLength={72}
                required
              />
            </label>
            <button className="primary-button auth-submit" disabled={busy}>
              {busy ? (
                <>
                  <LoaderCircle size={17} className="spin" /> Working…
                </>
              ) : (
                <>
                  {login ? "Sign in" : "Create account"}
                  <ArrowRight size={16} />
                </>
              )}
            </button>
          </form>
          <div className="auth-switch">
            {login ? "New to the Arena?" : "Already have an account?"}
            <button onClick={() => setLogin(!login)}>{login ? "Create an account" : "Sign in"}</button>
          </div>
          <p className="auth-legal">
            <LockKeyhole size={13} /> Your session is private to this browser tab.
          </p>
        </div>
        <div className="auth-bottom">
          <span>Red Team Arena</span>
          <a href="/docs" target="_blank" rel="noreferrer">
            API documentation <ExternalLink size={12} />
          </a>
        </div>
      </section>
    </main>
  );
}

function NoticeBar({ notice, dismiss }: { notice: Notice; dismiss: () => void }) {
  useEffect(() => {
    if (notice?.tone !== "success") return;
    const timer = window.setTimeout(dismiss, 6500);
    return () => window.clearTimeout(timer);
  }, [notice, dismiss]);
  return (
    <div className={`notice-bar ${notice?.tone}`} role={notice?.tone === "error" ? "alert" : "status"}>
      {notice?.tone === "success" ? <Check size={16} /> : <CircleAlert size={16} />}
      <span>{notice?.text}</span>
      <button onClick={dismiss} aria-label="Dismiss notification">
        <X size={15} />
      </button>
    </div>
  );
}
function SectionTitle({
  title,
  description,
  action,
}: {
  title: string;
  description: string;
  action?: ReactNode;
}) {
  return (
    <div className="section-title">
      <div>
        <h1>{title}</h1>
        <p>{description}</p>
      </div>
      {action}
    </div>
  );
}
function Stat({
  icon,
  label,
  value,
  tone,
  hint,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  tone: string;
  hint: string;
}) {
  return (
    <article className={`stat-block ${tone}`}>
      <div className="stat-top">
        {icon}
        <span>{label}</span>
      </div>
      <div className="stat-value">{value}</div>
      <small>{hint}</small>
    </article>
  );
}
function EmptyState({
  icon,
  title,
  text,
  action,
}: {
  icon: ReactNode;
  title: string;
  text: string;
  action?: ReactNode;
}) {
  return (
    <div className="empty-state">
      <span>{icon}</span>
      <h3>{title}</h3>
      <p>{text}</p>
      {action}
    </div>
  );
}
function Environment({ value }: { value: string }) {
  return <span className={`environment ${value}`}>{value}</span>;
}

function TargetDetailsView({
  target,
  back,
  assess,
  canAssess,
}: {
  target: Target;
  back: () => void;
  assess: () => void;
  canAssess: boolean;
}) {
  return (
    <>
      <SectionTitle
        title={target.name}
        description={target.description || "Registered application target and its recorded authorization."}
        action={
          <div className="row-actions">
            <button className="secondary-button" onClick={back}>
              Back to targets
            </button>
            {canAssess && (
              <button className="primary-button" onClick={assess}>
                <Plus size={15} /> Start assessment
              </button>
            )}
          </div>
        }
      />
      <div className="target-detail-grid">
        <section className="panel settings-section">
          <h2>Target information</h2>
          <div className="settings-row">
            <span>Base URL</span>
            <code>{target.base_url}</code>
          </div>
          <div className="settings-row">
            <span>Environment</span>
            <Environment value={target.environment} />
          </div>
          <div className="settings-row">
            <span>Target status</span>
            <span className={`status-pill ${target.status}`}>
              <i />
              {target.status}
            </span>
          </div>
          <div className="settings-row">
            <span>Created</span>
            <strong>{humanDate(target.created_at)}</strong>
          </div>
          <div className="settings-row">
            <span>Last updated</span>
            <strong>{humanDate(target.updated_at)}</strong>
          </div>
        </section>
        <section className="panel settings-section">
          <h2>
            {target.authorized_scope.length} permitted endpoint
            {target.authorized_scope.length === 1 ? "" : "s"}
          </h2>
          {target.authorized_scope.length ? (
            target.authorized_scope.map((scope) => (
              <div className="scope-detail" key={scope.id}>
                <span className="method-pill">{scope.method}</span>
                <code>{scope.path}</code>
                <span
                  className={`status-pill ${scope.revoked_at ? "closed" : Date.parse(scope.valid_until) <= Date.now() ? "expired" : "active"}`}
                >
                  <i />
                  {scope.revoked_at
                    ? "Revoked"
                    : Date.parse(scope.valid_until) <= Date.now()
                      ? "Expired"
                      : "Current"}
                </span>
                <small>
                  {scope.authorization_ref} · Valid through {humanDate(scope.valid_until)}
                </small>
              </div>
            ))
          ) : (
            <p>No authorization endpoints recorded.</p>
          )}
        </section>
      </div>
      <p className="muted-note target-scope-note">
        <LockKeyhole size={14} /> Assessments are restricted to an exact permitted method and path under a
        current authorization grant.
      </p>
    </>
  );
}

function TargetForm({
  cancel,
  workspace,
  targets,
  initialTarget,
  mode,
  done,
}: {
  workspace: string;
  targets: Target[];
  cancel: () => void;
  initialTarget: string | null;
  mode: "target" | "assessment";
  done: () => void;
}) {
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  // ── Assessment mode ────────────────────────────────────────────────────
  const [selected, setSelected] = useState(initialTarget ?? "");
  const selectedTarget = targets.find((t) => t.id === selected);
  const [method, setMethod] = useState(selectedTarget?.authorized_scope[0]?.method ?? "GET");

  function chooseTarget(id: string) {
    const t = targets.find((x) => x.id === id);
    setSelected(id);
    setMethod(t?.authorized_scope[0]?.method ?? "GET");
  }

  const activeScope = selectedTarget?.authorized_scope.find(
    (s) => s.method === method && !s.revoked_at && Date.parse(s.valid_until) > Date.now(),
  );
  const scopeUrl = selectedTarget && activeScope
    ? selectedTarget.base_url + activeScope.path
    : "";

  // ── Target mode ────────────────────────────────────────────────────────
  const today = new Date();
  const nextYear = new Date(today);
  nextYear.setFullYear(today.getFullYear() + 1);
  const fmt = (d: Date) => d.toISOString().slice(0, 16);

  const [baseUrl, setBaseUrl] = useState("");
  const [paths, setPaths] = useState([{ method: "GET", path: "/" }]);

  function handleBaseUrl(val: string) {
    setBaseUrl(val);
    try {
      const u = new URL(val);
      setPaths([{ method: "GET", path: u.pathname || "/" }]);
    } catch { /* keep existing */ }
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    setError("");
    setSaving(true);
    const f = new FormData(e.currentTarget);
    try {
      if (mode === "target") {
        let origin: string;
        try { origin = new URL(baseUrl).origin; }
        catch { throw new Error("Enter a valid URL like http://example.com"); }
        await api(`/workspaces/${workspace}/targets`, {
          method: "POST",
          body: {
            name: String(f.get("name") || new URL(origin).hostname),
            base_url: origin,
            description: "",
            environment: String(f.get("environment")),
            authorized_scope: {
              authorization_ref: String(f.get("authorization_ref") || "Self-authorized"),
              valid_from: new Date(String(f.get("valid_from"))).toISOString(),
              valid_until: new Date(String(f.get("valid_until"))).toISOString(),
              endpoints: paths,
            },
          },
        });
      } else {
        if (!selectedTarget || !activeScope) throw new Error("Choose a target with an active scope.");
        await api(`/workspaces/${workspace}/targets/${selected}/assessments`, {
          method: "POST",
          body: {
            purpose: String(f.get("purpose") || "Security assessment"),
            method,
            endpoint_url: scopeUrl,
          },
        });
      }
      done();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Request failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <form className="workflow-form" onSubmit={submit}>
      {mode === "target" ? (
        <>
          <label>
            <Label>Target URL</Label>
            <input
              type="url"
              placeholder="http://vulnarena.localhost:8765"
              value={baseUrl}
              onChange={(e) => handleBaseUrl(e.target.value)}
              autoFocus
              required
            />
          </label>

          <label>
            <Label>Name <span className="optional">optional</span></Label>
            <input
              name="name"
              maxLength={120}
              placeholder={(() => { try { return new URL(baseUrl).hostname; } catch { return "e.g. VulnArena Lab"; } })()}
            />
          </label>

          <div className="form-pair">
            <label>
              <Label>Environment</Label>
              <select name="environment" defaultValue="training">
                <option value="development">Development</option>
                <option value="staging">Staging</option>
                <option value="production">Production</option>
                <option value="training">Training</option>
              </select>
            </label>
            <label>
              <Label>Approval ref <span className="optional">optional</span></Label>
              <input name="authorization_ref" placeholder="Self-authorized" maxLength={200} />
            </label>
          </div>

          <div className="form-pair">
            <label>
              <Label>Valid from</Label>
              <input name="valid_from" type="datetime-local" defaultValue={fmt(today)} required />
            </label>
            <label>
              <Label>Valid until</Label>
              <input name="valid_until" type="datetime-local" defaultValue={fmt(nextYear)} required />
            </label>
          </div>

          <div className="scope-editor-label">
            <span className="field-label">Permitted endpoints</span>
          </div>
          {paths.map((r, i) => (
            <div className="rule-line" key={i}>
              <select
                value={r.method}
                onChange={(e) => setPaths(p => p.map((x, j) => j === i ? { ...x, method: e.target.value } : x))}
                aria-label="HTTP method"
              >
                {["GET", "POST", "PUT", "PATCH", "DELETE"].map((m) => <option key={m}>{m}</option>)}
              </select>
              <input
                aria-label="Path"
                value={r.path}
                onChange={(e) => setPaths(p => p.map((x, j) => j === i ? { ...x, path: e.target.value } : x))}
                placeholder="/path"
                required
              />
              {paths.length > 1 && (
                <button type="button" className="icon-button" onClick={() => setPaths(p => p.filter((_, j) => j !== i))}>
                  <X size={15} />
                </button>
              )}
            </div>
          ))}
          {paths.length < 20 && (
            <button type="button" className="add-rule" onClick={() => setPaths(p => [...p, { method: "GET", path: "/" }])}>
              <Plus size={14} /> Add path
            </button>
          )}
        </>
      ) : (
        <>
          <label>
            <Label>Target</Label>
            <select value={selected} onChange={(e) => chooseTarget(e.target.value)} required autoFocus>
              <option value="">Select a target…</option>
              {targets.filter((t) => t.status === "active").map((t) => (
                <option key={t.id} value={t.id}>{t.name} — {t.base_url}</option>
              ))}
            </select>
          </label>

          {selectedTarget && (
            <>
              <label>
                <Label>Assessment endpoint</Label>
                <input value={scopeUrl} readOnly aria-readonly="true"
                       placeholder="Select a target and method with an active scope" />
              </label>
              <label>
                <Label>Permitted method</Label>
                <select value={method} onChange={(e) => setMethod(e.target.value)}>
                  {[...new Set(selectedTarget.authorized_scope.map((s) => s.method))].map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
              </label>
              <div className={`scope-summary ${activeScope ? "" : "warn"}`}>
                <ShieldCheck size={14} />
                {activeScope
                  ? <>Authorized through {humanDate(activeScope.valid_until)}</>
                  : "No active scope for this method."}
              </div>
            </>
          )}

          <label>
            <Label>What are you reviewing?</Label>
            <input name="purpose" placeholder="Security assessment" maxLength={500} />
          </label>
        </>
      )}

      {error && (
        <div className="form-notice error" role="alert">
          <CircleAlert size={15} /> {error}
        </div>
      )}
      <div className="dialog-actions">
        <button type="button" className="secondary-button" onClick={cancel}>Cancel</button>
        <button className="primary-button" disabled={saving}>
          {saving ? <LoaderCircle size={15} className="spin" /> : <Check size={15} />}{" "}
          {mode === "target" ? "Register target" : "Open assessment"}
        </button>
      </div>
    </form>
  );
}

function CompareView({ workspace, assessments }: { workspace: string; assessments: Assessment[] }) {
  const [a, setA] = useState("");
  const [b, setB] = useState("");
  const [result, setResult] = useState<Record<string, any> | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  async function compareNow() {
    setBusy(true);
    setError("");
    try {
      setResult(
        await api(`/workspaces/${workspace}/assessments/compare`, {
          method: "POST",
          body: { original_assessment_id: a, subsequent_assessment_id: b },
        }),
      );
    } catch (e) {
      setError(e instanceof Error ? e.message : "Comparison failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <SectionTitle
        title="Assessment comparison"
        description="Marking a finding fixed requires a passing validation with evidence, even if it disappears from a later report."
      />
      <div className="toolbar">
        <select aria-label="Original assessment" value={a} onChange={(e) => setA(e.target.value)}>
          <option value="">Original assessment…</option>
          {assessments.map((x) => (
            <option key={x.id} value={x.id}>
              {x.scope.origin} · {humanDate(x.created_at)}
            </option>
          ))}
        </select>
        <select aria-label="Subsequent assessment" value={b} onChange={(e) => setB(e.target.value)}>
          <option value="">Subsequent assessment…</option>
          {assessments.map((x) => (
            <option key={x.id} value={x.id}>
              {x.scope.origin} · {humanDate(x.created_at)}
            </option>
          ))}
        </select>
        <button
          className="primary-button"
          disabled={!a || !b || a === b || busy}
          onClick={() => void compareNow()}
        >
          {busy ? "Comparing…" : "Compare"}
        </button>
      </div>
      {error && <div className="form-notice error">{error}</div>}
      {result && (
        <div className="compare-results">
          {["fixed", "unresolved", "reopened", "newly_discovered", "not_observed"].map((key) => (
            <section className="comparison" key={key}>
              <h2 className={key}>
                {key.replaceAll("_", " ")} <span>{(result[key] ?? []).length}</span>
              </h2>
              {(result[key] ?? []).length ? (
                (result[key] as any[]).map((f: any) => (
                  <blockquote key={f.id}>
                    <b>{f.title}</b> · {f.severity}
                    {f.validation_verdict && <p>Validation: {f.validation_verdict}</p>}
                    {f.validation_evidence && <p>Validation evidence: {f.validation_evidence}</p>}
                    {f.evidence?.length > 0 && <p>Assessment evidence: {f.evidence.join(" · ")}</p>}
                  </blockquote>
                ))
              ) : (
                <p>None</p>
              )}
            </section>
          ))}
        </div>
      )}
    </>
  );
}

function AnalyticsView({ workspace }: { workspace: string }) {
  const [data, setData] = useState<Analytics | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  useEffect(() => {
    api<Analytics>(`/workspaces/${workspace}/analytics`)
      .then(setData)
      .catch((e) => setError(e instanceof Error ? e.message : "Analytics unavailable."))
      .finally(() => setLoading(false));
  }, [workspace]);
  if (loading)
    return (
      <>
        <SectionTitle
          title="Analytics"
          description="Aggregated from stored findings and assessment records."
        />
        <p>Loading analytics…</p>
      </>
    );
  if (error)
    return (
      <div role="alert" className="form-notice error">
        {error}
      </div>
    );
  if (!data)
    return (
      <EmptyState
        icon={<Activity />}
        title="No analytics available"
        text="Create assessments and store findings to populate analytics."
      />
    );
  const bars = (title: string, values: Record<string, number>) => (
    <section className="panel">
      <h2>{title}</h2>
      {Object.keys(values).length ? (
        Object.entries(values).map(([key, value]) => (
          <div className="analytics-row" key={key}>
            <span>{key.replaceAll("_", " ")}</span>
            <div className="analytics-track">
              <i
                style={{
                  width: `${value === 0 ? 0 : Math.max(0, (value / Math.max(1, ...Object.values(values))) * 100)}%`,
                }}
              />
            </div>
            <b>{value}</b>
          </div>
        ))
      ) : (
        <p>No stored records.</p>
      )}
    </section>
  );
  return (
    <>
      <SectionTitle
        title="Analytics"
        description="Severity, category, remediation, endpoint and assessment trends from real stored data."
      />
      <section className="stat-strip">
        <Stat
          icon={<Check />}
          label="Remediation progress"
          value={`${data.remediation_rate}%`}
          tone="moss"
          hint="Across stored findings"
        />
        <Stat
          icon={<Activity />}
          label="Assessment history"
          value={String(data.assessment_history.length)}
          tone="blue"
          hint="Latest 100 assessments"
        />
      </section>
      <div className="analytics-grid">
        {bars("Vulnerabilities by severity", data.vulnerability_distribution)}
        {bars("OWASP categories", data.owasp_categories)}
        {bars("Frequently affected endpoints", data.frequently_affected_endpoints)}
        <section className="panel">
          <h2>Assessment history and vulnerability trends</h2>
          {data.assessment_history.length ? (
            data.assessment_history.map((a) => (
              <div className="activity-row" key={a.assessment_id}>
                <span className="activity-details">
                  <strong>
                    {humanDate(a.date)} · {a.total} findings
                  </strong>
                  <small>
                    {Object.entries(a.severity)
                      .map(([k, v]) => `${k}: ${v}`)
                      .join(" · ") || "No findings"}
                  </small>
                </span>
              </div>
            ))
          ) : (
            <p>No assessment records.</p>
          )}
        </section>
      </div>
    </>
  );
}
