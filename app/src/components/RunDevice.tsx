import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { diagnostic } from "../lib/diagnostics";
import { bridge, type Api } from "../lib/api";
import type { Session } from "../lib/stm32";
import { Icon } from "./Icons";

type Mode = "touch" | "desktop" | "external";
type Connection = { mode: "desktop" | "manual" } | { mode: "external"; screen: string };
type Port = { port: string; description: string };

export function RunDevice({ api, onWrite }: { api: Api; onWrite: () => void }) {
  const { t, i18n } = useTranslation();
  const [mode, setMode] = useState<Mode>("touch");
  const [connection, setConnection] = useState<Connection | null>(null);
  const [session, setSession] = useState<Session | null>(null);
  const [pairCode, setPairCode] = useState("");
  const [ports, setPorts] = useState<Port[]>([]);
  const [screen, setScreen] = useState("");
  const [error, setError] = useState("");
  const [traffic, setTraffic] = useState<string[]>([]);
  const [errors, setErrors] = useState(0);
  const [choosing, setChoosing] = useState(false);
  const refresh = useRef(onWrite);
  refresh.current = onWrite;

  const scanId = useRef(0);
  const scan = async () => {
    const id = ++scanId.current;
    setError("");
    try {
      const list = await api.tool<Port[]>("list_serial_ports");
      if (id !== scanId.current) return;
      setPorts(list);
      setScreen(old => list.some(p => p.port === old) ? old : "");
      if (!list.length) setError(t("stm32.noPorts"));
    } catch (e) {
      if (id === scanId.current) setError(String(e));
    }
  };

  const select = (next: Mode, manual = false) => {
    scanId.current++;
    setError("");
    setTraffic([]);
    setErrors(0);
    setPairCode("");
    setSession(null);
    setMode(next);
    setConnection(next === "desktop" ? { mode: manual ? "manual" : "desktop" } : null);
    if (next === "external") void scan();
  };

  const chooseDevice = async () => {
    setChoosing(true);
    try {
      const file = await bridge.chooseDevice?.(t("stm32.chooseDevice"));
      if (file) select("desktop");
    } catch {
      setError(t("stm32.missingDevice"));
    } finally {
      setChoosing(false);
    }
  };

  useEffect(() => {
    if (!connection) return;
    let active = true;
    let retry: number | undefined;
    let ws: WebSocket;
    const open = (attempt: number) => {
      ws = new WebSocket(`ws://127.0.0.1:${api.port}/ws/stm32?token=${encodeURIComponent(api.token)}`);
      ws.onopen = () => {
        if (!active) return;
        const config = connection.mode === "external" ? connection : { ...connection, lang: i18n.language };
        ws.send(JSON.stringify(config));
      };
      ws.onmessage = e => {
        if (!active) return;
        const msg = JSON.parse(e.data);
        if (msg.type === "ready") {
          setSession(msg);
          setPairCode("");
        } else if (msg.type === "pair") {
          setPairCode(msg.code);
        } else if (msg.type === "traffic") {
          if (msg.dirty) refresh.current();
          setErrors(msg.errors);
          if (connection.mode === "external" && msg.frames.length) {
            const frames = msg.frames.map(([dir, raw]: [string, string]) => dir + " " + raw.toUpperCase());
            setTraffic(prev => [...frames.reverse(), ...prev].slice(0, 100));
          }
        } else if (msg.type === "error") {
          if (msg.message === "OpenDGUS_Device") setError(t("stm32.missingDevice"));
          else if (msg.message === "STM32 pairing timed out") setError(t("stm32.pairFailed"));
          else setError(diagnostic(t, msg.message));
        }
      };
      ws.onclose = e => {
        if (!active) return;
        if (e.code === 4409 && attempt < 5) {
          retry = window.setTimeout(() => open(attempt + 1), 120 * (attempt + 1));
          return;
        }
        if (e.code !== 1000) setError(prev => prev || t(e.code === 4409 ? "stm32.busy" : "stm32.lost"));
        setSession(null);
        setPairCode("");
        setConnection(null);
        if (connection.mode !== "external") setMode("touch");
      };
    };
    open(0);
    return () => {
      active = false;
      window.clearTimeout(retry);
      ws.close();
    };
  }, [api, connection]);

  return <section className="run-device">
    <label className="row gap small"><Icon name="chip" size={15} />{t("stm32.device")}
      <span className="spacer" />
      {connection && <><span className={session ? "live-dot" : ""} />{t(session ? "stm32.online" : "stm32.connecting")}</>}
    </label>
    <select aria-label={t("stm32.device")} value={mode} disabled={choosing} onChange={e => select(e.target.value as Mode)}>
      <option value="touch">{t("stm32.touch")}</option>
      <option value="desktop">OpenDGUS_Device · STM32</option>
      <option value="external">{t("stm32.hardware")}</option>
    </select>
    {mode === "touch" && <>
      <button className="btn" disabled={choosing} onClick={() => select("desktop")}>
        <Icon name="chip" />{t("stm32.launchDevice")}
      </button>
      <span className="small muted">{t("stm32.touchHint")}</span>
      <div className="row gap">
        <button className="link small" disabled={choosing} onClick={() => select("desktop", true)}>{t("stm32.pairOpen")}</button>
        {bridge.chooseDevice && <button className="link small" disabled={choosing} onClick={chooseDevice}>
          {t("stm32.chooseDevice")}</button>}
      </div>
    </>}
    {mode === "external" && <>
      <div className="row gap-sm">
        <select aria-label={t("stm32.screen")} value={screen} disabled={!!connection} onChange={e => setScreen(e.target.value)}>
          <option value="">{t("stm32.screen")}</option>
          {ports.map(p => <option key={p.port} value={p.port}>{p.port} · {p.description}</option>)}
        </select>
        <button className="btn sm" title={t("stm32.refresh")} disabled={!!connection} onClick={scan}><Icon name="refresh" /></button>
      </div>
      {!connection && <button className="btn primary sm" disabled={!screen} onClick={() => {
        setError("");
        setTraffic([]);
        setErrors(0);
        setConnection({ mode: "external", screen });
      }}>{t("stm32.connect")}</button>}
    </>}
    {pairCode && <>
      <label className="small">{t("stm32.code")}<input readOnly onFocus={e => e.target.select()} value={pairCode} /></label>
      <span className="small muted">{t("stm32.codeHint")}</span>
    </>}
    {session && <span className="mono small">{session.baud} · 8N1 · CRC16 {t(session.crc ? "stm32.crcOn" : "stm32.crcOff")}</span>}
    {session && !session.upload && <span className="small">{t("stm32.noUpload")}</span>}
    {connection && <button className="btn sm" onClick={() => select(mode === "external" ? "external" : "touch")}>
      {t("stm32.disconnect")}</button>}
    {mode === "external" && (!!traffic.length || errors > 0) && <details>
      <summary className="small">{t("stm32.monitor")} · {t("stm32.errors")} {errors}</summary>
      <pre>{traffic.join("\n")}</pre>
    </details>}
    {error && <span role="alert" className="small">{error}</span>}
  </section>;
}
