import { useState, type CSSProperties } from "react";
import { api } from "../api";
import type { Run } from "../App";

export type Sighting = {
  id: number;
  name: string;
  heard: string;
  kind: "monster" | "npc";
  confirmed: boolean;
  searching: boolean;
  gone: boolean;
  color: number;
  image: { file: string; page: string; license: string; author: string } | null;
};

export type Member = {
  name: string;
  color: number;
  status: "present" | "away" | "removed";
  speakers: string[];
  kind: "ai" | "player" | "companion";
  note: string;
  about?: string;
  portrait?: boolean;
  hp?: number;
  max_hp?: number;
  conditions?: string[];
};

type Props = {
  run: Run;
  enabled: boolean;
  inSession: boolean;
  sightings: Sighting[];
  party: Member[];
};

/** Cor propria do personagem, usada na ficha, no cartao e na transcricao. */
export const who = (color: number) => ({ "--who": `var(--who-${color})` }) as CSSProperties;

const GROUPS = [
  ["npc", "Personagens do mestre"],
  ["monster", "Criaturas"],
] as const;

/** Quem esta em cena. Nada daqui entra no contexto do personagem nem gasta tokens. */
export function InScene({ run, enabled, inSession, sightings, party }: Props) {
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null);
  const [added, setAdded] = useState("");
  const [kind, setKind] = useState<Sighting["kind"]>("npc");
  const post = (path: string, body?: unknown) => run(() => api(path, "POST", body));
  const move = (name: string, status: Member["status"]) => run(() => api("/party", "PUT", { name, status }));
  const presence = (id: number, present: boolean) => post(`/monsters/${id}/presence`, { present });
  const away = party.filter((m) => m.status === "away");
  const gone = sightings.filter((s) => s.gone);
  const removed = party.filter((m) => m.status === "removed");

  return (
    <section className="in-scene scene" aria-labelledby="in-scene-title">
      <h2 id="in-scene-title">Em cena</h2>
      <button
        className={enabled ? "active" : ""}
        aria-pressed={enabled}
        onClick={() => run(() => api("/monsters/enabled", "PUT", { enabled: !enabled }))}
      >
        {enabled ? "Desligar" : "Mostrar quem está em cena"}
      </button>

      {enabled && (
        <>
          <h3 className="group-title">Grupo</h3>
          <ul className="party">
            {party.filter((m) => m.status === "present").map((m) => (
              <li key={m.name} className={m.kind} title={m.about ?? m.note} style={who(m.color)}>
                {m.portrait ? (
                  <img src="/api/character/portrait" alt="" />
                ) : (
                  <span className="initial" aria-hidden="true">{m.name.slice(0, 1)}</span>
                )}
                <span className="who">
                  <strong>{m.name}</strong>
                  <small>
                    {m.hp !== undefined ? `${m.hp}/${m.max_hp} PV` : m.note}
                    {m.conditions && m.conditions.length > 0 && ` · ${m.conditions.join(", ")}`}
                  </small>
                </span>
                {m.kind !== "ai" && (
                  <span className="chip-actions">
                    <button title="Saiu de cena" aria-label={`${m.name} saiu de cena`} onClick={() => move(m.name, "away")}>
                      saiu
                    </button>
                    <button title="Tirar do grupo" aria-label={`Tirar ${m.name} do grupo`} onClick={() => move(m.name, "removed")}>
                      ×
                    </button>
                  </span>
                )}
              </li>
            ))}
          </ul>

          {GROUPS.map(([group, title]) => {
            const list = sightings.filter((s) => s.kind === group && !s.gone);
            if (list.length === 0) return null;
            return (
              <div key={group}>
                <h3 className="group-title">{title}</h3>
                <div className="bestiary">
                  {list.map((s) => (
                    <article key={s.id} className={s.confirmed ? "beast confirmed" : "beast"} style={who(s.color)}>
                      {s.image ? (
                        <img src={`/api/monsters/image/${s.image.file}`} alt={`Ilustração: ${s.name}`} />
                      ) : (
                        s.searching && <p className="no-image">Procurando imagem…</p>
                      )}
                      {editing?.id === s.id ? (
                        <form
                          onSubmit={(e) => {
                            e.preventDefault();
                            void post(`/monsters/${s.id}/rename`, { name: editing.name });
                            setEditing(null);
                          }}
                        >
                          <input
                            autoFocus
                            aria-label="Nome correto"
                            value={editing.name}
                            onChange={(e) => setEditing({ id: s.id, name: e.target.value })}
                            onKeyDown={(e) => {
                              if (e.key === "Escape") {
                                e.stopPropagation();
                                setEditing(null);
                              }
                            }}
                          />
                          <button disabled={editing.name.trim().length < 2}>Salvar</button>
                        </form>
                      ) : (
                        <h3>
                          {s.name} {s.confirmed ? <span title="Confirmado">✓</span> : <small>é isso?</small>}
                        </h3>
                      )}
                      <div className="beast-actions">
                        {!s.confirmed && <button onClick={() => post(`/monsters/${s.id}/confirm`)}>Confirmar</button>}
                        <button onClick={() => setEditing({ id: s.id, name: s.name })}>Corrigir</button>
                        {s.image && <button onClick={() => post(`/monsters/${s.id}/next-image`)}>Outra imagem</button>}
                        <button onClick={() => presence(s.id, false)}>Saiu de cena</button>
                        <button onClick={() => run(() => api(`/monsters/${s.id}`, "DELETE"))}>Remover</button>
                      </div>
                      {s.image && (
                        <small className="credit">
                          <a href={s.image.page} target="_blank" rel="noreferrer">
                            {s.image.author} · {s.image.license}
                          </a>
                        </small>
                      )}
                    </article>
                  ))}
                </div>
              </div>
            );
          })}
          {sightings.length === 0 && <p className="empty">Ninguém mais foi citado ainda.</p>}

          {away.length + gone.length > 0 && (
            <>
              <h3 className="group-title">Saíram de cena</h3>
              <ul className="party gone">
                {[
                  ...away.map((m) => ({ key: m.name, name: m.name, color: m.color, back: () => move(m.name, "present") })),
                  ...gone.map((s) => ({ key: `s${s.id}`, name: s.name, color: s.color, back: () => presence(s.id, true) })),
                ].map((g) => (
                  <li key={g.key} style={who(g.color)}>
                    <span className="initial" aria-hidden="true">{g.name.slice(0, 1)}</span>
                    <strong>{g.name}</strong>
                    <span className="chip-actions">
                      <button onClick={g.back}>voltou</button>
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
          {removed.length > 0 && (
            <p className="hint">
              Fora do grupo:{" "}
              {removed.map((m) => (
                <button key={m.name} className="quiet" onClick={() => move(m.name, "present")}>
                  trazer {m.name} de volta
                </button>
              ))}
            </p>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void post("/monsters", { name: added, kind });
              setAdded("");
            }}
          >
            <select aria-label="Tipo" value={kind} onChange={(e) => setKind(e.target.value as Sighting["kind"])}>
              <option value="npc">NPC</option>
              <option value="monster">criatura</option>
            </select>
            <input
              value={added}
              onChange={(e) => setAdded(e.target.value)}
              aria-label="Adicionar pelo nome"
              placeholder="Adicionar pelo nome"
              disabled={!inSession}
            />
            <button disabled={!inSession || added.trim().length < 2}>Adicionar</button>
          </form>
        </>
      )}
    </section>
  );
}
