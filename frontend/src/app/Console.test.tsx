import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { api, download, upload, type Assessment, type Finding } from "../api/client";
import { Inspector } from "./Inspector";
import { ReportsView } from "./ReportsView";
import { DashboardView } from "./DashboardView";
import { ImportZap } from "./ImportZap";
import { emptyRecords } from "./records";

vi.mock("../api/client", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../api/client")>()),
  api: vi.fn(),
  savedToken: vi.fn(),
  download: vi.fn(),
  upload: vi.fn(),
}));
const created_at = new Date().toISOString();
const assessment: Assessment = {
  id: "run",
  scope_id: "scope",
  purpose: "Review",
  created_by: "user",
  closed_at: null,
  closed_by: null,
  created_at,
  scope: {
    id: "scope",
    method: "GET",
    path: "/a",
    authorized_by: "user",
    authorization_ref: "ref",
    valid_from: new Date(Date.now() - 60000).toISOString(),
    valid_until: new Date(Date.now() + 60000).toISOString(),
    origin: "https://example.org",
    target_id: "target",
  },
};
const issue: Finding = {
  id: "issue",
  title: "First finding",
  description: "Recorded description",
  remediation_recommendation: "Review policy",
  severity: "high",
  cvss_score: 7.4,
  cwe: "CWE-1",
  owasp_category: null,
  affected_endpoint: "https://example.org/a",
  assessment_id: "run",
  verification_status: "new",
  remediation_status: "open",
  created_at,
  evidence: [{ id: "e", created_at, source: "ZAP", excerpt: "Scanner excerpt" }],
};
const resolved = {
  ...issue,
  id: "second",
  title: "Second finding",
  remediation_status: "fixed",
  verification_status: "confirmed",
  severity: "critical",
};
const records = { ...emptyRecords, items: [issue, resolved] };
const path = "/workspaces/w/assessments/run/findings/issue";
const props = { workspace: "w", role: "owner" as const, assessments: [assessment], records };
describe("Workspace workflows", () => {
  beforeEach(() => vi.resetAllMocks());
  it("uses current statuses in the summary, chart, and open queue", async () => {
    vi.mocked(api).mockResolvedValue({
      vulnerability_distribution: { critical: 1, high: 1 },
      owasp_categories: {},
      remediation_rate: 50,
    });
    const inspect = vi.fn(),
      user = userEvent.setup();
    render(
      <DashboardView
        {...props}
        targets={[]}
        go={vi.fn()}
        openAssessments={1}
        createTarget={vi.fn()}
        inspect={inspect}
      />,
    );
    await screen.findByText("TOTAL FINDINGS");
    await user.click(screen.getByRole("button", { name: "Critical" }));
    expect(screen.getByText("Active Exposure").querySelector("b")).toHaveTextContent("0");
    expect(screen.getByText("Verified Resolved").querySelector("b")).toHaveTextContent("1");
    await user.click(screen.getByRole("button", { name: "7d" }));
    expect(screen.getByRole("slider")).toHaveAttribute("aria-valuemax", "7");
    await user.click(screen.getByRole("button", { name: /CVSS 7.4/ }));
    expect(inspect).toHaveBeenCalledWith(issue);
    expect(screen.queryByText(resolved.title)).not.toBeInTheDocument();
  });
  it("submits follow-up, status and evidence through the original assessment", async () => {
    vi.mocked(api).mockImplementation(async (url, options) => {
      if (url.endsWith("/status")) return { available: true };
      if (url.endsWith("/assistant")) return { items: [] };
      if (url.endsWith("/analyze"))
        return {
          id: "ai",
          created_at,
          model: "Gemini",
          result: { root_cause: "Analysis result", secure_code_example: "Recommendation" },
        };
      if (options?.method === "PATCH") return { ...issue, remediation_status: "in_remediation" };
      if (url.endsWith("/findings")) return [{ ...resolved, id: issue.id }];
      return [];
    });
    const user = userEvent.setup();
    render(
      <Inspector
        workspace="w"
        item={issue}
        assessment={assessment}
        role="analyst"
        validation={false}
        close={vi.fn()}
        refresh={vi.fn()}
      />,
    );
    await user.type(screen.getByLabelText("Ask Gemini"), "Explain the finding");
    await user.click(screen.getByRole("button", { name: "Ask Gemini" }));
    expect(api).toHaveBeenCalledWith(path + "/assistant/analyze", {
      method: "POST",
      body: { message: "Explain the finding" },
    });
    await screen.findAllByText("Analysis result");
    await user.click(screen.getByRole("tab", { name: "HTTP Evidence" }));
    expect(screen.getByText("Scanner excerpt")).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Validation" }));
    await user.click(screen.getByRole("button", { name: /In Review/ }));
    expect(api).toHaveBeenCalledWith(path, {
      method: "PATCH",
      body: { verification_status: "in_remediation", remediation_status: "in_remediation" },
    });
    await user.click(screen.getByRole("button", { name: /Fixed/ }));
    expect(screen.getByLabelText("Expected result")).toHaveFocus();
    await user.type(screen.getByLabelText("Expected result"), "Expected");
    await user.type(screen.getByLabelText("Observed result"), "Observed");
    await user.type(screen.getByLabelText("Validation evidence"), "Evidence");
    await user.click(screen.getByRole("button", { name: "Save validation" }));
    expect(api).toHaveBeenCalledWith(path + "/validations", {
      method: "POST",
      body: { expected: "Expected", observed: "Observed", evidence: "Evidence", verdict: "pass" },
    });
    expect(await screen.findByRole("status")).toHaveTextContent("Validation saved");
  });
  it("imports only for the selected authorized assessment", async () => {
    vi.mocked(upload).mockResolvedValue({ created: 1, updated: 0, duplicates: 0, skipped_out_of_scope: 0 });
    const done = vi.fn(),
      user = userEvent.setup();
    render(
      <ImportZap
        workspace="w"
        assessments={[assessment, { ...assessment, id: "closed", closed_at: created_at }]}
        initial=""
        close={vi.fn()}
        start={vi.fn()}
        done={done}
      />,
    );
    expect(screen.getAllByRole("option")).toHaveLength(2);
    const file = new File(["{}"], "report.json", { type: "application/json" });
    await user.upload(screen.getByLabelText(/Passive ZAP/), file);
    await user.click(screen.getByRole("button", { name: "Import report" }));
    expect(upload).toHaveBeenCalledWith("/workspaces/w/assessments/run/findings/import-zap", file);
    expect(done).toHaveBeenCalledOnce();
  });
  it("configures a printable preview independently from the full PDF edition", async () => {
    vi.mocked(api).mockResolvedValue([]);
    const user = userEvent.setup();
    render(<ReportsView {...props} />);
    const paper = within(screen.getByRole("article"));
    expect(paper.getAllByText("Scanner excerpt")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Executive" }));
    expect(paper.queryByText("Scanner excerpt")).not.toBeInTheDocument();
    await user.click(screen.getByRole("checkbox", { name: "Evidence" }));
    expect(paper.getAllByText("Scanner excerpt")).toHaveLength(2);
    await user.click(screen.getByRole("button", { name: "Export full PDF" }));
    expect(download).toHaveBeenCalledWith(
      "/workspaces/w/assessments/run/report.pdf",
      "arena-assessment-run.pdf",
    );
  });
});

describe("Assessment form", () => {
  it("submits the authorized endpoint shown when the modal first opens", async () => {
    const user = userEvent.setup();
    const origin = "https://example.org";
    const scope = { ...assessment.scope, method: "POST" };
    const { ArenaApp } = await import("./ArenaApp");
    const { savedToken } = await import("../api/client");
    vi.mocked(savedToken).mockReturnValue("test-session");
    vi.spyOn(window, "scrollTo").mockImplementation(() => {});
    vi.mocked(api).mockImplementation(async (url, options) => {
      if (url === "/me")
        return { email: "test@example.org", workspaces: [{ workspace_id: "w", role: "owner" }] };
      if (url.endsWith("/targets?limit=100"))
        return {
          total: 1,
          items: [
            {
              name: "Test target",
              id: "target",
              base_url: origin,
              status: "active",
              environment: "staging",
              authorized_scope: [scope],
            },
          ],
        };
      if (url.endsWith("/assessments?limit=100")) return { total: 0, items: [] };
      if (url.endsWith("/analytics"))
        return { vulnerability_distribution: {}, owasp_categories: {}, remediation_rate: 0 };
      if (options?.method === "POST") return assessment;
      return [];
    });
    render(<ArenaApp />);
    await screen.findByText("No stored findings yet");
    await user.click(screen.getByRole("button", { name: "Targets" }));
    await user.click(screen.getByRole("button", { name: "Assessment" }));
    const form = within(screen.getByRole("dialog"));
    expect(form.getByLabelText("Assessment endpoint")).toHaveValue(origin + "/a");
    expect(form.getByLabelText("Permitted method")).toHaveValue("POST");
    await user.type(form.getByLabelText("What are you reviewing?"), "Review");
    await user.click(form.getByRole("button", { name: "Open assessment" }));
    expect(api).toHaveBeenCalledWith("/workspaces/w/targets/target/assessments", {
      method: "POST",
      body: { purpose: "Review", method: "POST", endpoint_url: origin + "/a" },
    });
    vi.restoreAllMocks();
  });
});

describe("Gemini activity terminal", () => {
  beforeEach(() => vi.resetAllMocks());
  it("blocks unconfigured runs and lets the analyst recheck without losing the question", async () => {
    let configured = false;
    vi.mocked(api).mockImplementation(async (url) => {
      if (url.endsWith("/status"))
        return { available: configured, provider: "gemini", model: "configured-model" };
      if (url.endsWith("/validations")) return [];
      return { items: [] };
    });
    const user = userEvent.setup();
    render(
      <Inspector
        workspace="w"
        item={issue}
        assessment={assessment}
        role="analyst"
        validation={false}
        close={vi.fn()}
        refresh={vi.fn()}
      />,
    );
    expect(await screen.findByText("Setup required")).toBeVisible();
    const input = screen.getByLabelText("Ask Gemini");
    await user.type(input, "Keep this question");
    const submit = screen.getByRole("button", { name: "Ask Gemini" });
    expect(submit).toBeDisabled();
    configured = true;
    await user.click(screen.getByRole("button", { name: "Recheck Gemini configuration" }));
    await screen.findByText("Configured");
    expect(submit).toBeEnabled();
    expect(input).toHaveValue("Keep this question");
    expect(vi.mocked(api).mock.calls.some(([url]) => url.endsWith("/analyze"))).toBe(false);
  });
  it("shows real pending and completed states without printing prompts or evidence", async () => {
    const { AssistantView } = await import("./AssistantView");
    let finish!: (value: unknown) => void;
    const pending = new Promise((resolve) => {
      finish = resolve;
    });
    vi.mocked(api).mockImplementation(async (url) => {
      if (url.endsWith("/findings")) return [issue];
      if (url.endsWith("/status")) return { available: true, model: "configured-model" };
      if (url.endsWith("/analyze")) return pending;
      return { items: [] };
    });
    const user = userEvent.setup();
    render(<AssistantView workspace="w" assessments={[assessment]} role="analyst" />);
    await user.selectOptions(screen.getByRole("combobox", { name: "Assessment" }), assessment.id);
    await screen.findByText("Configured");
    await user.type(screen.getByLabelText("Question for the assistant"), "Private question");
    await user.click(screen.getByRole("button", { name: "Analyze" }));
    const log = screen.getByRole("log");
    expect(log).toHaveTextContent("Waiting for the analysis response");
    expect(log).toHaveTextContent("1 stored evidence item");
    expect(log).not.toHaveTextContent("Private question");
    expect(log).not.toHaveTextContent("Scanner excerpt");
    expect(screen.getByRole("combobox", { name: "Stored finding" })).toBeDisabled();
    expect(screen.queryByText("Complete")).not.toBeInTheDocument();
    finish({ id: "entry", model: "configured-model", created_at, result: { summary: "Returned summary" } });
    await screen.findByText("Returned summary");
    expect(log).toHaveTextContent("Saved analysis received");
    expect(log).not.toHaveTextContent("Waiting for the analysis response");
  });
  it("distinguishes rate limiting and keeps raw failures out of the terminal", async () => {
    vi.mocked(api).mockImplementation(async (url) => {
      if (url.endsWith("/status")) return { available: true, model: "configured-model" };
      if (url.endsWith("/validations")) return [];
      if (url.endsWith("/analyze"))
        throw Object.assign(new Error("private provider output"), { status: 429 });
      return { items: [] };
    });
    const user = userEvent.setup();
    render(
      <Inspector
        workspace="w"
        item={issue}
        assessment={assessment}
        role="analyst"
        validation={false}
        close={vi.fn()}
        refresh={vi.fn()}
      />,
    );
    await screen.findByText("Configured");
    await user.click(screen.getByRole("button", { name: "Suggest a question" }));
    await user.click(screen.getByRole("button", { name: "Ask Gemini" }));
    await screen.findByText(/rate limit reached/);
    expect(screen.getByRole("log")).not.toHaveTextContent("private provider output");
    expect(screen.getByRole("button", { name: "Ask Gemini" })).toBeEnabled();
  });
});
