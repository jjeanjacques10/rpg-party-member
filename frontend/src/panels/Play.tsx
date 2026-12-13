import { useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

export type PlayView = {
  state: {
    hp: number;
    temp_hp: number;
    conditions: string[];
    death_successes: number;
    death_failures: number;
    stable: boolean;
    dead: boolean;
    in_combat: boolean;
    action: number;
    bonus: boolean;
    reaction: boolean;
    attacks_left: number;
  };
  max_hp: number;
  attacks_per_action: number;
  hit_dice_left: number;
  hit_die: number;
  resources: { key: string; name: string; left: number }[];
  conditions: string[];
  suggestions: { id: number; label: string; heard: string }[];
};

type Props = { run: Run; view: PlayView | null; character: string; inSession: boolean };

/** Ficha em jogo: o app aplica as regras; o mestre continua decidindo o que acontece. */
export function Play({ run, view, character, inSession }: Props) {
  const [amount, setAmount] = useState("5");
  const [message, setMessage] = useState("");
  useEffect(() => setMessage(""), [character]);
  if (!view) return null;

  const { state } = view;
  const value = Math.max(0, Math.min(999, Number(amount) || 0));
  const act = (action: string, extra: { value?: number; name?: string } = {}) =>
    run(async () => setMessage((await api<{ message: string }>("/play", "POST", { action, ...extra })).message));
  const resolve = (id: number, apply: boolean) =>
    run(async () => setMessage((await api<{ message: string }>(`/play/suggestions/${id}`, "POST", { apply })).message));

  const attacks = state.attacks_left || (state.action ? view.attacks_per_action : 0);
  const down = state.hp <= 0 && !state.dead;

  return (
    <section className="play" aria-labelledby="play-title">
      <h2 id="play-title">{character} em jogo</h2>

      {view.suggestions.map((s) => (
        <div key={s.id} className="heard-event" role="alert">
          <span>
            Ouvi: <strong>{s.label}</strong> <small>“{s.heard}”</small>
          </span>
          <button className="strong" onClick={() => resolve(s.id, true)}>Aplicar</button>
          <button onClick={() => resolve(s.id, false)}>Ignorar</button>
        </div>
      ))}

      <div className="hp-row">
        <div className="hp">
          <strong>{state.hp}</strong>
          <span>/ {view.max_hp} PV{state.temp_hp > 0 && ` (+${state.temp_hp} temp.)`}</span>
        </div>
        <progress max={view.max_hp} value={state.hp} aria-label="Pontos de vida" />
        <input type="number" min={0} max={999} value={amount} aria-label="Quantidade de vida" onChange={(e) => setAmount(e.target.value)} />
        <button disabled={!value || state.dead} onClick={() => act("damage", { value })}>Dano</button>
        <button disabled={!value || state.dead} onClick={() => act("heal", { value })}>Cura</button>
        <button disabled={state.dead} onClick={() => act("temp_hp", { value })}>Temporária</button>
      </div>

      {(down || state.dead) && (
        <p className="death" role="status">
          {state.dead ? "Morto." : state.stable ? "Estável, inconsciente." : "Inconsciente."}
          {down && !state.stable && (
            <>
              {" "}Sucessos {"●".repeat(state.death_successes)}{"○".repeat(3 - state.death_successes)} · Falhas{" "}
              {"●".repeat(state.death_failures)}{"○".repeat(Math.max(0, 3 - state.death_failures))}
            </>
          )}
        </p>
      )}

      <div className="play-group">
        {state.in_combat ? (
          <>
            <span className={state.action ? "economy" : "economy spent"}>Ação {state.action}</span>
            <span className={state.bonus ? "economy" : "economy spent"}>Bônus</span>
            <button className={state.reaction ? "economy" : "economy spent"} onClick={() => act("reaction")}>Reação</button>
            <span className={attacks ? "economy" : "economy spent"}>Ataques {attacks}</span>
          </>
        ) : (
          <span className="muted">Fora de combate: sem limite de ações.</span>
        )}
        <button className="strong" disabled={state.dead} onClick={() => act("turn")}>Meu turno</button>
        {state.in_combat && <button onClick={() => act("end_combat")}>Fim do combate</button>}
      </div>

      <div className="play-group">
        {view.resources.map((r) => (
          <button key={r.key} disabled={!inSession || r.left <= 0 || state.hp <= 0} onClick={() => act("resource", { name: r.key })}>
            {r.name} <small>{r.left > 0 ? r.left : "esgotado"}</small>
          </button>
        ))}
      </div>

      <div className="play-group" role="group" aria-label="Condições">
        {view.conditions.map((name) => {
          const on = state.conditions.includes(name);
          return (
            <button key={name} className={on ? "condition on" : "condition"} aria-pressed={on} onClick={() => act("condition", { name, value: on ? 0 : 1 })}>
              {name}
            </button>
          );
        })}
      </div>

      <div className="play-group">
        <button onClick={() => act("rest", { name: "curto" })}>Descanso curto</button>
        <button disabled={!inSession || view.hit_dice_left <= 0 || state.hp <= 0} onClick={() => act("hit_die")}>
          Gastar dado de vida <small>d{view.hit_die} · {view.hit_dice_left}</small>
        </button>
        <button onClick={() => act("rest", { name: "longo" })}>Descanso longo</button>
        <button className="quiet" onClick={() => window.confirm("Restaurar vida, condições e recursos?") && act("reset")}>
          Restaurar ficha
        </button>
      </div>

      <p className="play-message" role="status">{message}</p>
    </section>
  );
}
