import type { VarType } from "./types";

export interface Register {
  name: string;
  vp: number;
  type: VarType;
}

export interface Session {
  baud: number;
  crc: boolean;
  upload: boolean;
  project: string;
  variables: Register[];
  pages: { id: number; name: string }[];
}

export interface Board {
  ack: number;
  received: number;
  vp: number;
  value: number;
  led: boolean;
}

export function hexVp(vp: number) {
  return "0x" + vp.toString(16).padStart(4, "0").toUpperCase();
}

export function parseVp(text: string, count: number) {
  if (!/^(?:0x)?[\da-f]{1,4}$/i.test(text.trim())) return null;
  const vp = parseInt(text, 16);
  return vp + count <= 65536 ? vp : null;
}

export function parseWord(text: string, count: number, type?: VarType) {
  const raw = text.trim();
  if (!/^(?:-?\d+|0x[\da-f]+)$/i.test(raw)) return null;
  const n = Number(raw);
  const limit = 2 ** (count * 16);
  const min = !type || type.startsWith("int") ? -limit / 2 : 0;
  const max = type?.startsWith("int") && !/^0x/i.test(raw) ? limit / 2 : limit;
  return n >= min && n < max ? n : null;
}

export function signedValue(value: number, type?: VarType) {
  if (type === "int16") return (value << 16) >> 16;
  if (type === "int32") return value | 0;
  return value;
}
