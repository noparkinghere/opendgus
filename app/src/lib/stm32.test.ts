import { describe, expect, it } from "vitest";
import { hexVp, parseVp, parseWord, signedValue } from "./stm32";

describe("STM32 serial console", () => {
  it("uses hex VP addresses, enforcing the last word boundary", () => {
    expect(parseVp("5000", 2)).toBe(0x5000);
    expect(parseVp("0xFFFF", 2)).toBeNull();
    expect(parseVp("0xFFFF", 1)).toBe(65535);
    expect(parseVp("12zz", 1)).toBeNull();
    expect(hexVp(132)).toBe("0x0084");
  });

  it("accepts signed decimal and raw bits without truncating oversized values", () => {
    expect(parseWord("-32768", 1, "int16")).toBe(-32768);
    expect(parseWord("32768", 1, "int16")).toBeNull();
    expect(parseWord("-1", 1, "uint16")).toBeNull();
    expect(parseWord("0xffff", 1, "int16")).toBe(65535);
    expect(parseWord("0x10000", 1)).toBeNull();
    expect(parseWord("4294967295", 2, "uint32")).toBe(4294967295);
    expect(parseWord("4294967296", 2)).toBeNull();
    expect(parseWord("1.2", 2)).toBeNull();
    expect(signedValue(0xfffffffe, "int32")).toBe(-2);
    expect(signedValue(0xffff, "int16")).toBe(-1);
    expect(signedValue(0xffff, "uint16")).toBe(65535);
  });
});
