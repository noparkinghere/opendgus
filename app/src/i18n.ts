import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import ro from "./locales/ro.json";
import ru from "./locales/ru.json";
import ruCatalog from "./locales/catalog/ru.json";
import zhCN from "./locales/zh-CN.json";

export const LANGUAGES = [
  { code: "en", label: "English" },
  { code: "ro", label: "Română" },
  { code: "ru", label: "Русский" },
  { code: "zh-CN", label: "简体中文" },
] as const;

function storedLang(): string {
  try {
    const l = localStorage.getItem("opendgus.lang");
    if (l && LANGUAGES.some((x) => x.code === l)) return l;
  } catch {
    /* storage unavailable */
  }
  const locale = navigator.language?.toLowerCase();
  if (locale === "ru" || locale?.startsWith("ru-")) return "ru";
  if (locale === "zh" || locale?.startsWith("zh-hans") || locale === "zh-cn" || locale === "zh-sg") return "zh-CN";
  return locale?.startsWith("ro") ? "ro" : "en";
}

i18n.on("languageChanged", (language) => {
  document.documentElement.lang = language;
});

const { messages, ...dgus } = ruCatalog;
void i18n.use(initReactI18next).init({
  resources: {
    en: { translation: en },
    ro: { translation: ro },
    ru: { translation: { ...ru, dgus }, metadata: messages },
    "zh-CN": { translation: zhCN },
  },
  lng: storedLang(),
  fallbackLng: "en",
  interpolation: { escapeValue: false },
  returnNull: false,
});

export function setLanguage(code: string) {
  void i18n.changeLanguage(code);
  try {
    localStorage.setItem("opendgus.lang", code);
  } catch {
    /* ignore */
  }
}

export default i18n;
