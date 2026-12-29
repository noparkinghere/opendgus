import type { TFunction } from "i18next";
import { catalogText } from "./catalogLocale";

// The Python tools also serve CLI and MCP clients. Match their known messages
// at the UI boundary and leave paths, IDs, vendor errors and compiler logs intact.
const messages: [RegExp, string][] = [
  [/^(Claude |)API error (\d+): (.+)$/s, "apiError"],
  [/^the request was continued by (.+)$/, "modelContinue"],
  [/^stopped after (\d+) tool rounds$/, "toolLimit"],
  [/^cannot reach (.+) \(is the server running\?\)$/, "noConnection"],
  [/^(.+): not a JSON model list$/, "modelList"],
  [/^unknown provider (.+)$/, "provider"],
  [/^no project\.json in (.+)$/s, "missingProject"],
  [/^(.+) already contains a project(?:; use open_project)?$/s, "existingProject"],
  [/^(?:[\w-]+: ){0,2}widget '[^']+' needs a variable \(var\)$/, "noVariable"],
  [/^outside the (\d+)x(\d+) screen$/, "outside"],
  [/^\w+ (\(.+\)) goes outside the (\d+)x(\d+) screen$/, "elementOutside"],
  [/^text "(.*)" needs (\d+x\d+) px but its box is (\d+x\d+); widen it or use a smaller size$/s, "textTooWide"],
  [/^number may need (\d+)px but the box leaves (-?\d+)px; widen it or lower the height$/, "numberTooWide"],
  [/^touch areas (\([^)]+\)) and (\([^)]+\)) overlap \(the first one wins on most units\)$/, "overlap"],
  [/^(?:[\w-]+: ){0,2}progress range (-?\d+\.\.-?\d+) must span 1\.\.200 values$/, "progressRange"],
  [/^VP (0x[\da-f]+) uses multiple encodings$/i, "textModes"],
  [/^(?:[\w-]+: ){0,2}["']?no variable '([^']+)'["']?$/, "missingVar"],
  [/^page (\d+)$/, "page"],
  [/^page images \((\d+) bytes\) do not fit at slot (\d+)$/, "pagesSize"],
  [/^(.+) does not fit at slot (\d+)$/, "slot"],
  [/^page (\d+): background image (.+) was not found$/, "backgroundMissing"],
  [/^page (\d+): (\d+) editable vendor objects retained only in the background; review imported controls$/, "legacyObjects"],
  [/^page (\d+): could not read editable objects \((.*)\)$/s, "legacyUnreadable"],
  [/^14\.bin could not be read \((.*)\)$/s, "legacyUnreadable14"],
  [/^(.+) -> slot (\d+) \((\d+) bytes\)$/, "uploaded"],
  [/^auto-dim (\d+)% after (\d+) s \(until power-off\)$/, "dim"],
  [/^auto-dim not applied: (.+)$/s, "dimFailed"],
  [/^STM32 exited with code (-?\d+)$/, "stmExit"],
];

export function diagnostic(t: TFunction, message: string): string {
  const text = catalogText(t, message);
  if (text !== message) return text;
  for (const [pattern, id] of messages) {
    const match = pattern.exec(message);
    if (match) return t("diagnostics." + id, { ...match, defaultValue: message });
  }
  const skipped = /^(\d+|touch): skipped a control \((.*)\)$/s.exec(message);
  if (skipped) return t("diagnostics.legacySkipped", {
    1: catalogText(t, skipped[1]), 2: catalogText(t, skipped[2]),
  });
  const flash = /^(.+) \((\d+) bytes, (\d+) slots\) does not fit in (\d+) MB flash; .+$/.exec(message);
  if (flash) return t("diagnostics.flash", { ...flash, 1: catalogText(t, flash[1]) });
  // Preserve the complete technical report for errors from Pydantic or a plug-in.
  if (/^\w+:\s+\d+ validation errors? for |^\d+ validation errors? for /.test(message)) {
    return t("diagnostics.validation") + "\n" + message;
  }
  if (message.startsWith("build failed:\n")) {
    return message.split("\n").map((line) => {
      const issue = /^(error|warning):\s*([^:]*):\s*(.+)$/.exec(line);
      return issue ? [catalogText(t, issue[2]), diagnostic(t, issue[3])].join(" — ") : catalogText(t, line);
    }).join("\n");
  }
  const widget = /^(\w+): (.+)$/.exec(message);
  if (widget) {
    const detail = catalogText(t, widget[2]);
    if (detail !== widget[2]) return detail;
  }
  return message;
}
