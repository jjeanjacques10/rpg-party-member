import { useEffect, useState } from "react";
import type { State } from "../api";
import { Seal } from "../ornaments";
import { clock, describe, micOpen } from "../status";

type Props = { state: State | null; connected: boolean; heard: string };

function useElapsed(key: string, active: boolean): number {
  const [seconds, setSeconds] = useState(0);
  useEffect(() => {
    setSeconds(0);
    if (!active) return;
    const started = Date.now();
    const timer = window.setInterval(() => setSeconds(Math.floor((Date.now() - started) / 1000)), 250);
    return () => window.clearInterval(timer);
  }, [key, active]);
  return seconds;
}

/** Faixa grande que se le de relance: texto, simbolo e cor, nunca so a cor. */
export function StatusBand({ state, connected, heard }: Props) {
  const status = describe(state, connected, heard);
  const seconds = useElapsed(`${status.kind}:${status.title}`, status.timed);
  const open = connected && micOpen(state);

  return (
    <div className={`band ${status.kind}`}>
      {/* a chave faz o lacre "carimbar" de novo quando o estado muda */}
      <Seal key={status.kind} kind={status.kind} />
      <div className="band-text" role="status">
        <strong>{status.title}</strong>
        {status.detail && <span>{status.detail}</span>}
      </div>
      {status.timed && <span className="band-clock" aria-hidden="true">{clock(seconds)}</span>}
      <span className={open ? "mic live" : "mic"}>{open ? "● microfone aberto" : "microfone fechado"}</span>
    </div>
  );
}
