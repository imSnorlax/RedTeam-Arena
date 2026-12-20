import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { DashboardView } from "./DashboardView";

const { apiMock } = vi.hoisted(() => ({ apiMock: vi.fn() }));
vi.mock("../api/client", () => ({ api: apiMock }));

describe("Overview", () => {
  beforeEach(() => {
    apiMock.mockReset();
  });
  it("shows stored severity metrics and routes quick actions", async () => {
    apiMock.mockResolvedValue({
      vulnerability_distribution: { critical: 1, high: 2, medium: 0, low: 0, info: 0 },
      owasp_categories: { "A01:2021": 2 },
      remediation_rate: 0,
      assessment_history: [],
      frequently_affected_endpoints: {},
    });
    const go = vi.fn();
    render(
      <DashboardView
        workspace="workspace-1"
        targets={[]}
        assessments={[]}
        role="owner"
        createTarget={vi.fn()}
        openAssessments={0}
        go={go}
      />,
    );
    expect(screen.getByRole("heading", { name: "Welcome in, Analyst" })).toBeInTheDocument();
    expect(await screen.findByText("TOTAL FINDINGS")).toBeInTheDocument();
    expect(screen.getByText("3", { selector: "strong" })).toBeInTheDocument();
    expect(screen.getByText("Access control")).toBeInTheDocument();
    expect(screen.getByText("Generate report")).toBeInTheDocument();
    const user = userEvent.setup();
    const critical = screen.getByRole("button", { name: "Critical 1" });
    await user.click(critical);
    expect(critical).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("33.3% of total")).toBeInTheDocument();
    await user.click(critical);
    expect(screen.getByText("TOTAL FINDINGS")).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Generate report" }));
    expect(go).toHaveBeenCalledWith("reports");
  });
  it("only shows the empty state after successful analytics with no findings", async () => {
    apiMock.mockResolvedValueOnce({
      vulnerability_distribution: {},
      owasp_categories: {},
      remediation_rate: 0,
      assessment_history: [],
      frequently_affected_endpoints: {},
    });
    render(
      <DashboardView
        workspace="workspace-1"
        targets={[]}
        assessments={[]}
        role="owner"
        createTarget={vi.fn()}
        openAssessments={0}
        go={vi.fn()}
      />,
    );
    expect(screen.getByRole("status")).toHaveTextContent("Loading exposure metrics");
    expect(await screen.findByText("No stored findings yet")).toBeInTheDocument();
    expect(screen.queryByText("TOTAL FINDINGS")).not.toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });
  it("keeps analytics visible without treating missing inventory as zero", async () => {
    apiMock.mockResolvedValueOnce({
      vulnerability_distribution: { medium: 7 },
      owasp_categories: { "OWASP A03": 6, Unclassified: 1 },
      remediation_rate: 14.3,
      assessment_history: [],
      frequently_affected_endpoints: {},
    });
    const props = {
      workspace: "workspace-1",
      targets: [],
      assessments: [],
      role: "viewer" as const,
      createTarget: vi.fn(),
      openAssessments: 0,
      go: vi.fn(),
    };
    const { rerender } = render(<DashboardView {...props} inventory="loading" />);
    expect(await screen.findByText("Loading assessments…")).toBeInTheDocument();
    expect(await screen.findByText("OWASP A03")).toBeInTheDocument();
    rerender(<DashboardView {...props} inventory="unavailable" />);
    expect(screen.getByText("Assessment history unavailable.")).toBeInTheDocument();
    expect(screen.queryByText("0 targets")).not.toBeInTheDocument();
    expect(screen.queryByText("No assessments recorded yet.")).not.toBeInTheDocument();
    expect(screen.getByText("14.3%")).toBeInTheDocument();
  });
  it("reports analytics API failure without claiming findings are empty", async () => {
    apiMock.mockRejectedValueOnce(new Error("Analytics unavailable"));
    render(
      <DashboardView
        workspace="workspace-1"
        targets={[]}
        assessments={[]}
        role="viewer"
        createTarget={vi.fn()}
        openAssessments={0}
        go={vi.fn()}
      />,
    );
    expect(await screen.findByRole("alert")).toHaveTextContent("Analytics unavailable");
    expect(screen.getByText("Workspace metrics could not be loaded")).toBeInTheDocument();
    expect(screen.queryByText("No stored findings yet")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Retry" })).toBeInTheDocument();
    expect(screen.queryByText("Generate report")).not.toBeInTheDocument();
    apiMock.mockResolvedValueOnce({
      vulnerability_distribution: { info: 4 },
      owasp_categories: { Unclassified: 4 },
      remediation_rate: 25,
      assessment_history: [],
      frequently_affected_endpoints: {},
    });
    await userEvent.click(screen.getByRole("button", { name: "Retry" }));
    expect(await screen.findByText("Unclassified")).toBeInTheDocument();
    expect(screen.getByText("25%")).toBeInTheDocument();
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
    expect(screen.queryByText("Access control")).not.toBeInTheDocument();
    expect(apiMock).toHaveBeenCalledTimes(2);
  });
});
