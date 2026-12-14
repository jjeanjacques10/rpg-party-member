import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

type Person = {
  subject: string;
  kind: "party" | "npc" | "creature";
  entries: { id: number; session_id: number; date: string; content: string }[];
};

const KINDS = { party: "grupo", npc: "personagem do mestre", creature: "criatura" } as const;

/** O que cada personagem fez, sessao a sessao. Escrito ao pausar a escuta; editavel. */
export function Chronicle({ run, refresh }: { run: Run; refresh: unknown }) {
  const [people, setPeople] = useState<Person[]>([]);
  const load = useCallback(async () => setPeople(await api<Person[]>("/chronicle")), []);
  useEffect(() => {
    void load();
  }, [load, refresh]);

  const change = (action: () => Promise<unknown>) =>
    run(async () => {
      await action();
      await load();
    });

  return (
    <div className="chronicle">
      <h2>Histórico por personagem</h2>
      {people.length === 0 && <p className="empty">Aparece depois que você pausar a escuta.</p>}
      {people.map((person) => (
        <details key={person.subject}>
          <summary>
            {person.subject} <small>{KINDS[person.kind] ?? person.kind}</small>
          </summary>
          {person.entries.map((entry) => (
            <article key={entry.id}>
              <label>
                Sessão {entry.session_id} {entry.date && `· ${entry.date}`}
                <textarea
                  key={entry.content}
                  rows={4}
                  maxLength={900}
                  defaultValue={entry.content}
                  onBlur={(e) => {
                    const content = e.target.value.trim();
                    if (content && content !== entry.content) {
                      void change(() => api(`/chronicle/${entry.id}`, "PATCH", { content }));
                    }
                  }}
                />
              </label>
              <button
                className="quiet"
                onClick={() =>
                  window.confirm(`Apagar este registro de ${person.subject}?`) &&
                  change(() => api(`/chronicle/${entry.id}`, "DELETE"))
                }
              >
                apagar
              </button>
            </article>
          ))}
        </details>
      ))}
    </div>
  );
}
