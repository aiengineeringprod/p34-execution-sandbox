import { describe, expect, test } from "vitest";
import { journeyFor } from "./journey";
import type { ExecutionStatus } from "./types";

const states = (status: ExecutionStatus | null) => journeyFor(status).map((step) => step.state);

describe("sandbox journey", () => {
  test("a completed run marches through every phase and ends done", () => {
    expect(states("completed")).toEqual(["done", "done", "done", "done", "done"]);
  });

  test("a killed run reached output capture and then ends as a failed terminal", () => {
    expect(states("killed")).toEqual(["done", "done", "done", "done", "failed"]);
  });

  test("a policy rejection never reaches the sandbox", () => {
    expect(states("rejected")).toEqual(["done", "pending", "pending", "pending", "failed"]);
  });

  test("a spawn failure reached the sandbox but never ran the process", () => {
    expect(states("failed")).toEqual(["done", "done", "pending", "pending", "failed"]);
  });

  test("an unknown outcome ran but its output was never captured", () => {
    expect(states("unknown_outcome")).toEqual(["done", "done", "done", "pending", "failed"]);
  });

  test("in-flight states show exactly one active phase", () => {
    for (const status of ["submitted", "sandboxed", "running", "output_captured"] as const) {
      expect(states(status).filter((state) => state === "active")).toHaveLength(1);
    }
  });

  test("with no selected run, every phase is pending", () => {
    expect(states(null).every((state) => state === "pending")).toBe(true);
  });

  test("the journey always has four phases followed by one terminal step", () => {
    expect(journeyFor("running").map((step) => step.key)).toEqual(
      ["submitted", "sandboxed", "running", "output_captured", "terminal"],
    );
  });
});
