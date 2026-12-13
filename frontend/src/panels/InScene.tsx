import { useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

export type Sighting = {
  id: number;
  name: string;
  heard: string;
  kind: "monster" | "npc";
  confirmed: boolean;
  searching: boolean;
  image: { file: string; page: string; license: string; author: string } | null;
};

type Member = {
  name: string;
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
  refresh: unknown; // muda quando o grupo pode ter mudado (vida, participantes, personagem)
};

const GROUPS = [
  ["npc", "Personagens do mestre"],
  ["monster", "Criaturas"],
] as const;

/** Quem esta em cena. Nada daqui entra no contexto do personagem nem gasta tokens. */
export function InScene({ run, enabled, inSession, sightings, refresh }: Props) {
  const [party, setParty] = useState<Member[]>([]);
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null);
  const [added, setAdded] = useState("");
  const [kind, setKind] = useState<Sighting["kind"]>("npc");
  const post = (path: string, body?: unknown) => run(() => api(path, "POST", body));

  useEffect(() => {
    if (enabled) void api<Member[]>("/party").then(setParty);
  }, [enabled, refresh]);

  return (
    <section className="in-scene" aria-labelledby="in-scene-title">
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
            {party.map((m) => (
              <li key={m.name} className={m.kind} title={m.about ?? m.note}>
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
              </li>
            ))}
          </ul>

          {GROUPS.map(([group, title]) => {
            const list = sightings.filter((s) => s.kind === group);
            if (list.length === 0) return null;
            return (
              <div key={group}>
                <h3 className="group-title">{title}</h3>
                <div className="bestiary">
                  {list.map((s) => (
                    <article key={s.id} className={s.confirmed ? "beast confirmed" : "beast"}>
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
