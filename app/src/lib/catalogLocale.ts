import type { TFunction } from "i18next";
import type { DgusControlInfo } from "./types";

// Backend descriptions have no message IDs. Treat punctuation in them as
// literal text. Only apply this to built-in metadata, never to project data.
export function catalogText(t: TFunction, text: string): string {
  if (!text) return text;
  return t(text, { ns: "metadata", keySeparator: false, nsSeparator: false, skipInterpolation: true, defaultValue: text });
}

export function controlTitle(t: TFunction, type: string, fallback = type.slice(4)): string {
  return t(`dgus.controls.${type.slice(4)}.title`, { defaultValue: fallback });
}

export function localizeControl(t: TFunction, control: DgusControlInfo): DgusControlInfo {
  return {
    ...control,
    title: controlTitle(t, control.type, control.title),
    description: t(`dgus.controls.${control.type.slice(4)}.desc`, { defaultValue: control.description }),
    kind: t(`dgus.kinds.${control.kind}`, { defaultValue: control.kind }),
    category: t(`dgus.categories.${control.category}`, { defaultValue: control.category }),
  };
}
