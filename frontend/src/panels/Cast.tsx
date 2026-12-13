import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

type Person = { slug: string; name: string; voice: string; active: boolean };
type Voice = { id: string; name: string; gender: "feminina" | "masculina"; native: boolean };

const label = (v: Voice) => `${v.name}${v.native ? "" : " (com sotaque)"}`;

/** Quem sao os personagens e a voz de cada um. */
export function Cast({ run, active }: { run: Run; active: string }) {
  const [people, setPeople] = useState<Person[]>([]);
  const [voices, setVoices] = useState<Voice[]>([]);

  const load = useCallback(async () => {
    setPeople(await api<Person[]>("/characters"));
    setVoices(await api<Voice[]>("/voices"));
  }, []);
  useEffect(() => {
    void load();
  }, [load, active]); // recarrega ao trocar de personagem ou importar uma ficha

  const choose = (slug: string, voice: string) =>
    run(async () => {
      await api(`/characters/${slug}/voice`, "PUT", { voice });
      await load();
    });

  const remove = (person: Person) => {
    const agreed = window.confirm(
      `Remover ${person.name} da lista?\n\nA pasta vai para data/backups e pode ser devolvida para ` +
        "characters/. As sessões gravadas continuam salvas.",
    );
    if (!agreed) return;
    void run(async () => {
      await api(`/characters/${person.slug}`, "DELETE");
      await load();
    });
  };

  return (
    <section className="cast" aria-labelledby="cast-title">
      <h2 id="cast-title">Personagens e vozes</h2>
      <ul>
        {people.map((p) => (
          <li key={p.slug} className={p.active ? "current" : undefined}>
            <strong>{p.name}</strong>
            <select aria-label={`Voz de ${p.name}`} value={p.voice} onChange={(e) => void choose(p.slug, e.target.value)}>
              {(["feminina", "masculina"] as const).map((gender) => (
                <optgroup key={gender} label={gender === "feminina" ? "Vozes femininas" : "Vozes masculinas"}>
                  {voices.filter((v) => v.gender === gender).map((v) => <option key={v.id} value={v.id}>{label(v)}</option>)}
                </optgroup>
              ))}
            </select>
            <button onClick={() => run(() => api("/voices/preview", "POST", { voice: p.voice }))}>Ouvir</button>
            {p.active ? (
              <span className="in-play">em jogo</span>
            ) : (
              <>
                <button onClick={() => run(() => api(`/characters/${p.slug}/use`, "POST"))}>Jogar com este</button>
                <button className="quiet" onClick={() => remove(p)}>Remover</button>
              </>
            )}
          </li>
        ))}
      </ul>
      <p className="muted">
        "Com sotaque" são vozes de outros idiomas lendo português. Para trocar de personagem, encerre a sessão.
        O personagem em jogo não pode ser removido.
      </p>
    </section>
  );
}
