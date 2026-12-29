import { useEffect, useRef, useState } from "react";
import { useTranslation } from "react-i18next";
import { diagnostic } from "../lib/diagnostics";
import { Api, bridge } from "../lib/api";
import { Board, hexVp, parseVp, parseWord, Session, signedValue } from "../lib/stm32";
import { Icon } from "./Icons";
import "./stm32.css";

type Mode = "virtual" | "pair" | "external";
type Port = { port: string; description: string };
type Traffic = {
  type: "traffic";
  board: Board | null;
  frames: [string, string][];
  errors: number;
  dirty: boolean;
};
type Event = (Session & { type: "ready" }) | Traffic | { type: "error"; message: string };
type Line = { id: number; time: string; dir: string; raw: string };

export default function Stm32() {
  const { t, i18n } = useTranslation();
  const [mode, setMode] = useState<Mode>("virtual");
  const [ports, setPorts] = useState<Port[]>([]);
  const [screen, setScreen] = useState("");
  const [mcu, setMcu] = useState("");
  const [session, setSession] = useState<Session | null>(null);
  const [board, setBoard] = useState<Board | null>(null);
  const [error, setError] = useState("");
  const [connecting, setConnecting] = useState(false);
  const [lines, setLines] = useState<Line[]>([]);
  const [errors, setErrors] = useState(0);
  const [address, setAddress] = useState("0x5000");
  const [value, setValue] = useState("1");
  const [count, setCount] = useState(1);
  const [page, setPage] = useState(0);
  const [poll, setPoll] = useState(false);
  const socket = useRef<WebSocket | null>(null);
  const retry = useRef<number | undefined>(undefined);
  const channel = useRef<BroadcastChannel | null>(null);
  const api = useRef<Api | null>(null);
  const seq = useRef(0);

  const refreshPorts = () => {
    void api.current?.tool<Port[]>("list_serial_ports").then(setPorts).catch(e => setError(String(e)));
  };

  const selectVp = (s: Session, vp: number) => {
    setAddress(hexVp(vp));
    setCount(s.variables.find(v => v.vp === vp)?.type.endsWith("32") ? 2 : 1);
    setPoll(false);
  };

  const closeSocket = () => {
    window.clearTimeout(retry.current);
    socket.current?.close();
    socket.current = null;
  };

  const disconnect = () => {
    closeSocket();
    setPoll(false);
    setSession(null);
    setBoard(null);
    setConnecting(false);
  };

  const connect = (client: Api, attempt = 0) => {
    setConnecting(true);
    setError("");
    const ws = new WebSocket(`ws://127.0.0.1:${client.port}/ws/stm32?token=${encodeURIComponent(client.token)}`);
    socket.current = ws;
    ws.onopen = () => ws.send(JSON.stringify({ mode, screen, mcu }));
    ws.onmessage = e => {
      if (socket.current !== ws) return;
      const msg: Event = JSON.parse(e.data);
      if (msg.type === "ready") {
        setSession(msg);
        selectVp(msg, msg.variables[0]?.vp ?? 0x5000);
        setPage(msg.pages[0].id);
        setLines([]);
        setErrors(0);
        setConnecting(false);
      } else if (msg.type === "error") {
        setError(diagnostic(t, msg.message));
      } else {
        if (msg.dirty) channel.current?.postMessage("refresh");
        setBoard(msg.board);
        setErrors(msg.errors);
        const time = new Date().toLocaleTimeString(i18n.language);
        const batch = msg.frames.map(([dir, raw]) => ({ id: ++seq.current, time, dir, raw }));
        if (batch.length) setLines(prev => [...batch.reverse(), ...prev].slice(0, 300));
      }
    };
    ws.onclose = e => {
      if (socket.current !== ws) return;
      // A newly opened window can reach the server before the old socket finishes closing.
      if (e.code === 4409 && attempt < 5) {
        retry.current = window.setTimeout(() => {
          if (socket.current === ws) connect(client, attempt + 1);
        }, 100 * (attempt + 1));
        return;
      }
      disconnect();
      setError(prev => prev || t(e.code === 4409 ? "stm32.busy" : "stm32.lost"));
    };
  };

  useEffect(() => {
    let active = true;
    window.addEventListener("pagehide", closeSocket);
    document.title = t("stm32.title") + " · OpenDGUS_Host";
    void bridge.getConfig().then(config => {
      if (!active) return;
      if (!config.port || !config.token) throw new Error(config.backendError ?? t("stm32.lost"));
      api.current = new Api(config.port, config.token);
      channel.current = new BroadcastChannel(`stm32-${config.port}`);
      connect(api.current);
    }).catch(e => setError(String(e)));
    return () => {
      active = false;
      window.removeEventListener("pagehide", closeSocket);
      closeSocket();
      channel.current?.close();
    };
  }, []);

  const vp = parseVp(address, count);
  const variable = session?.variables.find(v => v.vp === vp);
  const word = parseWord(value, count, variable?.type);
  const last = session?.variables.find(v => v.vp === board?.vp);
  const send = (cmd: number, addr: number | null, val: number | null = 0, words = count) => {
    if (socket.current?.readyState !== WebSocket.OPEN || addr === null || val === null) return;
    socket.current.send(JSON.stringify({ cmd, vp: addr, value: val, count: words }));
  };
  useEffect(() => {
    if (!poll || !session || vp === null) return;
    const timer = setInterval(() => send(0x83, vp), 500);
    return () => clearInterval(timer);
  }, [poll, session, vp, count]);

  const disabled = !!session || connecting;
  const portSelect = (label: string, selected: string, change: (v: string) => void) => (
    <select aria-label={label} value={selected} disabled={disabled} onChange={e => change(e.target.value)}>
      <option value="">{label}</option>
      {ports.map(p => <option key={p.port} value={p.port}>{p.port} · {p.description}</option>)}
    </select>
  );
  const validPorts = mode === "virtual" || (screen && (mode !== "pair" || (mcu && screen !== mcu)));

  return <main className="stm32">
    <header className="row gap">
      <Icon name="chip" size={24} />
      <h2>{t("stm32.title")}</h2>
      <span className="muted grow">{session?.project}</span>
      <span className={session ? "live-dot" : ""} />
      <span>{t(connecting ? "stm32.connecting" : session ? "stm32.online" : "stm32.offline")}</span>
    </header>

    <section>
      <div className="row gap">
        <select aria-label={t("stm32.mode")} value={mode} disabled={disabled} onChange={e => {
          setMode(e.target.value as Mode);
          setError("");
          if (e.target.value !== "virtual") refreshPorts();
        }}>
          {["virtual", "pair", "external"].map(k => <option value={k} key={k}>{t("stm32." + k)}</option>)}
        </select>
        {mode !== "virtual" && portSelect(t("stm32.screen"), screen, setScreen)}
        {mode === "pair" && portSelect(t("stm32.mcu"), mcu, setMcu)}
        {mode !== "virtual" && <button className="btn" disabled={disabled} onClick={refreshPorts} title={t("stm32.refresh")}><Icon name="refresh" /></button>}
        <button className={disabled ? "btn" : "btn primary"} disabled={!disabled && !validPorts}
          onClick={() => disabled ? disconnect() : api.current && connect(api.current)}>
          <Icon name="plug" size={15} />{t(disabled ? "stm32.disconnect" : "stm32.connect")}
        </button>
      </div>
      <div className="small muted stm-hint">{t("stm32." + mode + "Hint")}</div>
      {error && <div role="alert">{error}</div>}
      {session && !session.upload && <div role="alert">{t("stm32.noUpload")}</div>}
    </section>

    <div className="stm-panels">
      <section className="stm-board">
        <div className="row gap"><strong>{mode === "external" ? t("stm32.external") : "STM32F103C8"}</strong>
          <span className="spacer" /><code>{mode === "external" ? screen : "Cortex-M3"}</code></div>
        <div className="stm-bus mono">{mode === "external" ? screen : "USART1"} ⇄ DGUS UART2</div>
        <div className="mono">{session ? `${session.baud} · 8N1 · CRC16 ${t(session.crc ? "stm32.crcOn" : "stm32.crcOff")}` : "—"}</div>
        {mode !== "external" && <>
          <div className="row gap"><span className={board?.led ? "stm-led lit" : "stm-led"} />PC13
            <span className="spacer" /><code>ACK {board?.ack ?? 0} · RX {board?.received ?? 0}</code>
          </div>
          <div className="small muted">{t("stm32.last")}</div>
          <strong className="mono stm-result">{board?.received ? `${last?.name ?? ""} ${hexVp(board.vp)} = ${signedValue(board.value, last?.type)}` : "—"}</strong>
        </>}
      </section>

      <section className="stm-controls">
        {mode === "external" ? <p>{t("stm32.externalHelp")}</p> : <>
          <label>{t("stm32.variable")}
            <select disabled={!session} value={variable?.vp ?? ""} onChange={e => {
              if (e.target.value && session) selectVp(session, Number(e.target.value));
              else { setAddress(""); setPoll(false); }
            }}>
              <option value="">{t("stm32.manual")}</option>
              {session?.variables.map(v => <option key={v.name} value={v.vp}>{v.name} · {hexVp(v.vp)} · {v.type}</option>)}
            </select>
          </label>
          <div className="row gap">
            <label>VP (HEX)<input className={vp === null ? "invalid" : ""} value={address} onChange={e => {
              setAddress(e.target.value);
              setPoll(false);
              const v = session?.variables.find(v => v.vp === parseVp(e.target.value, 1));
              if (v) setCount(v.type.endsWith("32") ? 2 : 1);
            }} /></label>
            <label>{t("stm32.width")}<select value={count} disabled={!!variable} onChange={e => setCount(Number(e.target.value))}>
              <option value={1}>{t("stm32.bits16")}</option><option value={2}>{t("stm32.bits32")}</option>
            </select></label>
            <label>{t("stm32.value")}<input className={word === null ? "invalid" : ""} value={value}
              onChange={e => setValue(e.target.value)} /></label>
          </div>
          <div className="row gap">
            <button className="btn primary" disabled={!session || vp === null || word === null} onClick={() => send(0x82, vp, word)}>{t("stm32.write")}</button>
            <button className="btn" disabled={!session || vp === null} onClick={() => send(0x83, vp)}>{t("stm32.read")}</button>
            <label className="row small"><input type="checkbox" disabled={!session || vp === null} checked={poll} onChange={e => setPoll(e.target.checked)} />{t("stm32.poll")}</label>
          </div>
          <div className="row gap">
            <select aria-label={t("stm32.jump")} disabled={!session} value={page} onChange={e => setPage(Number(e.target.value))}>
              {session?.pages.map(p => <option key={p.id} value={p.id}>{p.id} · {p.name}</option>)}
            </select>
            <button className="btn" disabled={!session} onClick={() => send(0x82, 0x84, 0x5a010000 + page, 2)}>{t("stm32.jump")}</button>
          </div>
        </>}
      </section>
    </div>

    <section className="stm-monitor">
      <div className="row gap">
        <strong>{t("stm32.monitor")}</strong>
        <span className="muted small">{t("stm32.directions")}</span>
        <span className="spacer" />
        <span className="small">{t("stm32.errors")} {errors}</span>
        <button className="link" onClick={() => setLines([])}>{t("run.clearLog")}</button>
      </div>
      <div className="stm-log mono">
        {!lines.length && <p className="muted">{t("stm32.empty")}</p>}
        {lines.map(l => <div key={l.id}><time>{l.time}</time><b className={l.dir}>{l.dir}</b><span>{l.raw.toUpperCase()}</span></div>)}
      </div>
    </section>
  </main>;
}
