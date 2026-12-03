import { describe, expect, test } from "vitest";
import { formatLatency, outcomeSentence, presets, shortId, statusLabel } from "./format";
import type { ExecutionRecord } from "./types";

const base = { attempts: 1, result: null, error: null } as unknown as ExecutionRecord;

describe("format helpers", () => {
  test("latency switches from milliseconds to seconds at one second", () => {
    expect(formatLatency(999.4)).toBe("999 ms");
    expect(formatLatency(1500)).toBe("1.50 s");
  });

  test("status labels and short ids are readable", () => {
    expect(statusLabel("unknown_outcome")).toBe("unknown outcome");
    expect(shortId("abcdefghijk", 4)).toBe("abcd");
  });

  test("every status has an honest sentence and unknown outcome never claims success", () => {
    expect(outcomeSentence({ ...base, status: "unknown_outcome" })).toContain("Do not rerun");
    expect(outcomeSentence({ ...base, status: "failed" })).toContain("safe");
    expect(outcomeSentence({ ...base, status: "unknown_outcome" })).not.toMatch(/success|completed in/i);
  });

  test("presets are unique, bounded and mark fault injection as operator-only", () => {
    const ids = presets.map((preset) => preset.id);
    expect(new Set(ids).size).toBe(ids.length);
    for (const preset of presets) {
      expect(preset.deadline).toBeGreaterThanOrEqual(0.5);
      expect(preset.deadline).toBeLessThanOrEqual(10);
      if (preset.simulate !== "none") expect(preset.operatorOnly).toBe(true);
    }
    expect(presets.some((preset) => preset.expects === "contain")).toBe(true);
  });
});
