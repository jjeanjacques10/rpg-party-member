import { useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

export type Monster = {
  id: number;
  name: string;
  heard: string;
  confirmed: boolean;
  searching: boolean;
  image: { file: string; page: string; license: string; author: string } | null;
};

type Props = { run: Run; enabled: boolean; inSession: boolean; monsters: Monster[] };

/** Criaturas citadas na mesa. Nao entram no contexto do personagem e nao gastam tokens. */
export function Monsters({ run, enabled, inSession, monsters }: Props) {
  const [editing, setEditing] = useState<{ id: number; name: string } | null>(null);
  const [added, setAdded] = useState("");
  const post = (path: string, body?: unknown) => run(() => api(path, "POST", body));

  return (
    <section className="monsters" aria-labelledby="monsters-title">
      <h2 id="monsters-title">Monstros em cena</h2>
      <button
        className={enabled ? "active" : ""}
        aria-pressed={enabled}
        onClick={() => run(() => api("/monsters/enabled", "PUT", { enabled: !enabled }))}
      >
        {enabled ? "Desligar" : "Mostrar monstros citados"}
      </button>

      {enabled && (
        <>
          <div className="bestiary">
            {monsters.map((m) => (
              <article key={m.id} className={m.confirmed ? "beast confirmed" : "beast"}>
                {m.image ? (
                  <img src={`/api/monsters/image/${m.image.file}`} alt={`Ilustração: ${m.name}`} />
                ) : (
                  <p className="no-image">{m.searching ? "Procurando imagem…" : "Sem imagem"}</p>
                )}
                {editing?.id === m.id ? (
                  <form
                    onSubmit={(e) => {
                      e.preventDefault();
                      void post(`/monsters/${m.id}/rename`, { name: editing.name });
                      setEditing(null);
                    }}
                  >
                    <input
                      autoFocus
                      aria-label="Nome correto do monstro"
                      value={editing.name}
                      onChange={(e) => setEditing({ id: m.id, name: e.target.value })}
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
                    {m.name} {m.confirmed ? <span title="Confirmado">✓</span> : <small>é isso?</small>}
                  </h3>
                )}
                <div className="beast-actions">
                  {!m.confirmed && <button onClick={() => post(`/monsters/${m.id}/confirm`)}>Confirmar</button>}
                  <button onClick={() => setEditing({ id: m.id, name: m.name })}>Corrigir nome</button>
                  {m.image && <button onClick={() => post(`/monsters/${m.id}/next-image`)}>Outra imagem</button>}
                  <button onClick={() => run(() => api(`/monsters/${m.id}`, "DELETE"))}>Remover</button>
                </div>
                {m.image && (
                  <small className="credit">
                    <a href={m.image.page} target="_blank" rel="noreferrer">
                      {m.image.author} · {m.image.license}
                    </a>
                  </small>
                )}
              </article>
            ))}
          </div>
          {monsters.length === 0 && <p className="empty">Nenhuma criatura citada ainda.</p>}
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void post("/monsters", { name: added });
              setAdded("");
            }}
          >
            <input
              value={added}
              onChange={(e) => setAdded(e.target.value)}
              aria-label="Adicionar um monstro pelo nome"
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
