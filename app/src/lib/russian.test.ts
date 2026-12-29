import { describe, expect, it } from "vitest";
import { createInstance } from "i18next";
import en from "../locales/en.json";
import ro from "../locales/ro.json";
import ru from "../locales/ru.json";
import zh from "../locales/zh-CN.json";
import catalog from "../locales/catalog/ru.json";
import { catalogText, localizeControl } from "./catalogLocale";
import { diagnostic } from "./diagnostics";

function strings(value: unknown, path = ""): Record<string, string> {
  if (typeof value === "string") return { [path]: value };
  return Object.assign({}, ...Object.entries(value as Record<string, unknown>)
    .map(([key, child]) => strings(child, path ? `${path}.${key}` : key)));
}

describe("Russian interface", () => {
  it("covers the editor, device console and templates with matching placeholders", () => {
    const translated = strings(ru);
    const tokens = (s: string) => (s.match(/{{[^}]+}}/g) ?? []).sort();
    for (const other of [en, ro, zh]) {
      for (const [key, source] of Object.entries(strings(other))) {
        expect(translated[key]?.trim(), key).toBeTruthy();
        expect(tokens(translated[key]), key).toEqual(tokens(source));
      }
    }
    for (const [key, value] of Object.entries({ ...translated, ...strings(catalog) })) {
      expect(value.trim(), key).not.toEqual("");
      expect(value, key).not.toMatch(/[\uFFFD\u4E00-\u9FFF]|\?{3}/);
    }
  });

  it("resolves literal translation calls without English fallback", () => {
    const sources = import.meta.glob<string>(["../**/*.tsx", "../**/*.ts", "!../**/*.test.ts"], {
      query: "?raw", import: "default", eager: true,
    });
    const translated = strings(ru);
    expect(Object.keys(sources).length).toBeGreaterThan(20);
    for (const [file, source] of Object.entries(sources)) {
      for (const [, key] of source.matchAll(/\bt\(\s*["'](\w+(?:\.\w+)+)["']/g)) {
        expect(translated[key] ?? translated[key + "_one"], file + " " + key).toBeTruthy();
      }
    }
  });

  it("uses Russian number forms", async () => {
    const i18n = createInstance();
    await i18n.init({ lng: "ru", fallbackLng: false, resources: { ru: { translation: ru } } });
    expect([1, 2, 5, 11, 21].map(count => i18n.t("validate.pages", { count })))
      .toEqual(["1 страница", "2 страницы", "5 страниц", "11 страниц", "21 страница"]);
    for (const name of ["validate.pages", "validate.icons", "status.issues", "props.multi"]) {
      for (const count of [0, 1, 2, 5, 11, 12, 14, 21, 22, 25, 101, 112, 1.5]) {
        const plural = new Intl.PluralRules("ru").select(count);
        expect(i18n.t(name, { count })).toBe(strings(ru)[name + "_" + plural].replace("{{count}}", String(count)));
      }
    }
  });

  it("switches catalog language without changing cached metadata, values or technical IDs", async () => {
    const i18n = createInstance();
    const { messages, ...dgus } = catalog;
    await i18n.init({ lng: "ru", fallbackLng: "en", resources: {
      ru: { translation: { ...ru, dgus }, metadata: messages }, en: { translation: en },
    } });
    const entry = { type: "raw:bit_button", title: "Bit button", description: "Bit", category: "touch", kind: "touch", verified: "csharp" };
    expect(localizeControl(i18n.t, entry)).toMatchObject({ title: "Битовая кнопка", type: entry.type, kind: "Ввод" });
    for (const [key, value] of Object.entries(messages)) expect(catalogText(i18n.t, key), key).toBe(value);
    await i18n.changeLanguage("en");
    expect(localizeControl(i18n.t, entry)).toEqual(entry);
    expect(catalogText(i18n.t, "0.5deg")).toBe("0.5deg");
  });

  it("localizes diagnostics and preserves dimensions, addresses and file paths", async () => {
    const i18n = createInstance();
    await i18n.init({ lng: "ru", fallbackLng: false, interpolation: { escapeValue: false },
      resources: { ru: { translation: ru, metadata: catalog.messages } } });
    const path = "E:\\Проекты\\Дисплей & Датчик";
    expect(diagnostic(i18n.t, "no project.json in " + path)).toContain("В папке " + path);
    expect(diagnostic(i18n.t, "page 7")).toBe("Страница 7");
    expect(diagnostic(i18n.t, "number may need 145px but the box leaves 142px; widen it or lower the height"))
      .toContain("145 пкс, доступно 142 пкс");
    expect(diagnostic(i18n.t, "VP 0x51AB uses multiple encodings")).toBe("Для VP 0x51AB заданы разные кодировки.");
    expect(diagnostic(i18n.t, "build failed:\nerror: c12: outside the 800x480 screen"))
      .toBe("Ошибка сборки\nc12 — Элемент выходит за границы экрана 800×480.");
    expect(diagnostic(i18n.t, "touch: skipped a control (uses an external icon library)"))
      .toContain("используется внешняя библиотека значков");
    expect(diagnostic(i18n.t, "icons (8215392 bytes, 32 slots) does not fit in 16 MB flash; use fewer/smaller images or a bigger flash"))
      .toContain("В 16 МБ нет места");
    expect(diagnostic(i18n.t, "API key rejected")).toBe("Ключ API отклонён.");
    expect(diagnostic(i18n.t, "API error 429: limit")).toBe("Ошибка API 429. limit");
    expect(diagnostic(i18n.t, "Claude API error 503: offline")).toBe("Ошибка Claude API 503. offline");
    expect(diagnostic(i18n.t, "cannot reach http://localhost:11434 (is the server running?)"))
      .toBe("Нет связи с http://localhost:11434. Проверьте, запущен ли сервер.");
    const literal = "plugin-id 0x99 $t(common.close) {{1}}";
    expect(diagnostic(i18n.t, literal)).toBe(literal);
    expect(diagnostic(i18n.t, "no project.json in " + path + literal)).toContain(path + literal);
  });
});
