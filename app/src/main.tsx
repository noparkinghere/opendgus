import { lazy, StrictMode, Suspense } from "react";
import { createRoot } from "react-dom/client";
import "./i18n";
import "./styles.css";
import { App } from "./App";

const Stm32 = lazy(() => import("./components/Stm32"));

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    {location.hash === "#stm32" ? <Suspense fallback={null}><Stm32 /></Suspense> : <App />}
  </StrictMode>,
);
