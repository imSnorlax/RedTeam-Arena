import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import { WorkspaceShell } from "./WorkspaceShell";

describe("Workspace navigation", () => {
  it("retains comparison context, primary links, account actions and viewer permissions", async () => {
    const user = userEvent.setup();
    const navigate = vi.fn(),
      signOut = vi.fn();
    render(
      <WorkspaceShell
        screen="compare"
        role="viewer"
        email="review@example.org"
        navigate={navigate}
        signOut={signOut}
        createTarget={vi.fn()}
        importZap={vi.fn()}
      >
        <h1>Comparison results</h1>
      </WorkspaceShell>,
    );
    const nav = within(screen.getByRole("navigation", { name: "Workspace" }));
    expect(nav.getByRole("button", { name: "Remediation" })).toHaveAttribute("aria-current", "page");
    expect(screen.queryByRole("button", { name: "New Target" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Import ZAP" })).not.toBeInTheDocument();
    await user.click(nav.getByRole("button", { name: "Reports" }));
    expect(navigate).toHaveBeenCalledWith("reports");
    const toggle = screen.getByRole("button", { name: "Open navigation and account" });
    await user.click(toggle);
    const menu = within(screen.getByRole("dialog"));
    await user.click(menu.getByRole("button", { name: "AI Assistant" }));
    expect(navigate).toHaveBeenCalledWith("assistant");
    expect(screen.queryByRole("dialog")).not.toBeInTheDocument();
    await user.click(toggle);
    await user.click(menu.getByRole("button", { name: "Sign out" }));
    expect(signOut).toHaveBeenCalledOnce();
  });
});
