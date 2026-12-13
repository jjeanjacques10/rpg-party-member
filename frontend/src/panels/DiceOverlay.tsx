import { useEffect, useState } from "react";
import { can3d, clear3d, roll3d } from "./dice3d";

export type RolledDie = [sides: number, value: number, used: boolean];
export type Roll = {
  label: string;
  group: string;
  total: number;
  natural: string;
  dice: RolledDie[];
  parts: [name: string, value: number][];
  spoken: string;
};

const TUMBLE_MS = 1100;
const STAY_MS = 9000;

// Silhuetas proprias de cada dado; o d20 e um hexagono com a face triangular.
const SHAPES: Record<number, { outline: string; edges: string }> = {
  4: { outline: "32,6 60,56 4,56", edges: "M32 6 L32 40 M4 56 L32 40 L60 56" },
  6: { outline: "10,10 54,10 54,54 10,54", edges: "" },
  8: { outline: "32,3 58,32 32,61 6,32", edges: "M6 32 H58" },
  10: { outline: "32,3 59,26 32,61 5,26", edges: "M5 26 L32 40 L59 26 M32 40 V61" },
  12: { outline: "32,4 58,23 48,56 16,56 6,23", edges: "M32 14 L47 27 L41 46 H23 L17 27 Z" },
  20: { outline: "32,3 58,17 58,47 32,61 6,47 6,17", edges: "M32 13 L50 44 H14 Z M32 3 V13 M6 17 L14 44 M58 17 L50 44 M14 44 L32 61 L50 44" },
};

function Die({ die, rolling, natural }: { die: RolledDie; rolling: boolean; natural: string }) {
  const [sides, value, used] = die;
  const [face, setFace] = useState(value);
  useEffect(() => {
    if (!rolling) return setFace(value);
    const timer = window.setInterval(() => setFace(1 + Math.floor(Math.random() * sides)), 70);
    return () => window.clearInterval(timer);
  }, [rolling, sides, value]);

  const shape = SHAPES[sides] ?? SHAPES[6];
  const special = !rolling && used && natural ? (natural === "20" ? "crit" : "fail") : "";
  return (
    <div className={`die ${rolling ? "tumbling" : "landed"} ${!rolling && !used ? "dropped" : ""} ${special}`}>
      <svg viewBox="0 0 64 64">
        <polygon points={shape.outline} />
        <path d={shape.edges} />
      </svg>
      <strong>{face}</strong>
      <small>d{sides}</small>
    </div>
  );
}

function Card({ roll, settled }: { roll: Roll; settled: boolean }) {
  const still = settled || window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const [rolling, setRolling] = useState(!still);
  useEffect(() => {
    const timer = window.setTimeout(() => setRolling(false), still ? 0 : TUMBLE_MS);
    return () => window.clearTimeout(timer);
  }, [still]);

  return (
    <div className="roll-card">
      <h3>{roll.label}</h3>
      <div className="roll-dice" aria-hidden="true">
        {roll.dice.map((die, i) => <Die key={i} die={die} rolling={rolling} natural={roll.natural} />)}
      </div>
      <p className={rolling ? "roll-sum hidden" : "roll-sum"} aria-hidden="true">
        <span>{roll.dice.filter((d) => d[2]).map((d) => d[1]).join(" + ")} <small>dado</small></span>
        {roll.parts.filter(([, v]) => v).map(([name, v]) => (
          <span key={name}>{v > 0 ? "+" : "−"} {Math.abs(v)} <small>{name}</small></span>
        ))}
        <strong className={roll.natural === "20" ? "crit" : roll.natural === "1" ? "fail" : ""}>= {roll.total}</strong>
      </p>
      {!rolling && roll.natural === "20" && <p className="roll-flare crit">Vinte natural!</p>}
      {!rolling && roll.natural === "1" && <p className="roll-flare fail">Um natural…</p>}
      {/* o leitor de tela ouve so o resultado, depois que os dados param */}
      <p className="visually-hidden" role="status">{rolling ? "" : roll.spoken}</p>
    </div>
  );
}

type Batch = { id: number; rolls: Roll[] };
type Stage = { id: number; mode: "3d" | "settled" | "flat" };

export function DiceOverlay({ batch }: { batch: Batch | null }) {
  const [closed, setClosed] = useState(0);
  const [stage, setStage] = useState<Stage | null>(null);
  const mode = batch && stage?.id === batch.id ? stage.mode : null;

  // Primeiro os dados 3D caem na tela; depois aparece o cartao com a conta.
  useEffect(() => {
    if (!batch) return;
    let current = true;
    if (!can3d(batch.rolls)) {
      setStage({ id: batch.id, mode: "flat" });
      return;
    }
    setStage({ id: batch.id, mode: "3d" });
    void roll3d(batch.rolls).then((landed) => {
      if (current) setStage({ id: batch.id, mode: landed === null ? "flat" : "settled" });
    });
    return () => {
      current = false;
    };
  }, [batch]);

  useEffect(() => {
    if (!batch || !mode || mode === "3d") return;
    const timer = window.setTimeout(() => setClosed(batch.id), STAY_MS);
    return () => window.clearTimeout(timer);
  }, [batch, mode]);

  const hidden = !batch || closed === batch.id;
  useEffect(() => {
    if (closed) void clear3d();
  }, [closed]);

  return (
    <>
      <div id="dice-stage" aria-hidden="true" className={!hidden && mode !== "flat" ? "live" : ""} />
      {!hidden && mode && (
        <aside className="dice-overlay" aria-label="Dados rolados">
          <button className="dice-close" aria-label="Fechar os dados" onClick={() => setClosed(batch.id)}>×</button>
          {mode === "3d" ? (
            <p className="rolling-note" role="status">Rolando os dados…</p>
          ) : (
            batch.rolls.map((roll, i) => <Card key={`${batch.id}-${i}`} roll={roll} settled={mode === "settled"} />)
          )}
        </aside>
      )}
    </>
  );
}
