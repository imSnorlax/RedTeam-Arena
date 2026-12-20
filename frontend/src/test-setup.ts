import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Vitest runs without global hooks, so React Testing Library cannot register
// its automatic cleanup. Unmount every rendered tree after each test to keep
// independent tests from sharing DOM nodes and pending component effects.
afterEach(() => cleanup());

// jsdom has no native modal lifecycle. Reflect the open state for dialog tests.
if (!HTMLDialogElement.prototype.showModal) {
  HTMLDialogElement.prototype.showModal = function () {
    this.open = true;
  };
  HTMLDialogElement.prototype.close = function () {
    this.open = false;
  };
}
