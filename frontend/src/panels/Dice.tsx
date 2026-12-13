import { useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";
import { set3d, wants3d } from "./dice3d";

type Option = { label: string; group: string; modifier: number; damage: string };
type Outcome = { label: string; total: number; detail: string; natural: string; spoken: string };

const GROUPS: Record<string, string> = {
  pericia: "Perícias",
  salvaguarda: "Salvaguardas",
  teste: "Testes de atributo",
  outro: "Outras",
};
const signed = (n: number) => (n >= 0 ? `+${n}` : String(n));

/** Dados do personagem: o app rola, o mestre decide o que acontece. */
export function Dice({ run, sessionId, character }: { run: Run; sessionId: number | null; character: string }) {
  const [options, setOptions] = useState<Option[]>([]);
  const [chosen, setChosen] = useState("Percepção");
  const [mode, setMode] = useState("");
  const [last, setLast] = useState<Outcome | null>(null);
  const [solid, setSolid] = useState(wants3d());

  useEffect(() => {
    setLast(null);
    void api<Option[]>("/dice").then(setOptions).catch(() => setOptions([]));
  }, [sessionId, character]);

  if (!sessionId || options.length === 0) return null;

  const roll = (name: string) => run(async () => setLast(await api<Outcome>("/dice/roll", "POST", { name, mode })));
  const quick = options.filter((o) => o.label === "Iniciativa" || o.group === "ataque" || o.group === "dano");

  return (
    <section className="dice" aria-labelledby="dice-title">
      <h2 id="dice-title">Dados de {character}</h2>
      <div className="dice-quick">
        {quick.map((o) => (
          <button key={o.label} onClick={() => roll(o.label)}>
            {o.label} <small>{o.damage ? `${o.damage}${o.modifier ? signed(o.modifier) : ""}` : signed(o.modifier)}</small>
          </button>
        ))}
      </div>
      <div className="dice-pick">
        <select aria-label="Perícia, teste ou salvaguarda" value={chosen} onChange={(e) => setChosen(e.target.value)}>
          {Object.entries(GROUPS).map(([group, title]) => (
            <optgroup key={group} label={title}>
              {options.filter((o) => o.group === group).map((o) => (
                <option key={o.label} value={o.label}>{o.label} ({signed(o.modifier)})</option>
              ))}
            </optgroup>
          ))}
        </select>
        <select aria-label="Vantagem ou desvantagem" value={mode} onChange={(e) => setMode(e.target.value)}>
          <option value="">normal</option>
          <option value="vantagem">vantagem</option>
          <option value="desvantagem">desvantagem</option>
        </select>
        <button className="strong" onClick={() => roll(chosen)}>Rolar</button>
      </div>
      <label className="inline dice-3d">
        <input
          type="checkbox"
          checked={solid}
          onChange={(e) => {
            set3d(e.target.checked);
            setSolid(e.target.checked);
          }}
        />
        dados em 3D
      </label>
      <p className="dice-result" role="status">
        {last && (
          <>
            <strong className={last.natural === "20" ? "crit" : last.natural === "1" ? "fail" : ""}>{last.total}</strong>
            <span>
              {last.label}
              {last.natural === "20" && " · vinte natural!"}
              {last.natural === "1" && " · um natural"}
              <small> {last.detail}</small>
            </span>
          </>
        )}
      </p>
    </section>
  );
}
