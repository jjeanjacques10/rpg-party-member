import { useCallback, useEffect, useState } from "react";
import { api, type Participant, type State } from "../api";
import type { Run } from "../App";
import { Crest } from "../ornaments";

const PHRASE =
  "Esta é a minha voz para a campanha de hoje. Eu gosto de explorar ruínas antigas, conversar " +
  "com os moradores, resolver enigmas e, quando não tem outro jeito, partir para a batalha.";

type Props = {
  state: State | null;
  run: Run;
  people: Participant[];
  reload: () => void;
};

export function People({ state, run, people, reload }: Props) {
  const [form, setForm] = useState({ role: "jogador", player_name: "", character_name: "" });
  const [recording, setRecording] = useState<number | null>(null);
  const status = state?.status.voice ?? "off";

  useEffect(() => {
    if (status === "off") {
      setRecording(null);
      reload();
    }
  }, [status, reload]);

  const add = () =>
    run(async () => {
      await api("/participants", "POST", form);
      setForm({ role: "jogador", player_name: "", character_name: "" });
      reload();
    });

  const record = useCallback(
    (person: Participant) => {
      const agreed = window.confirm(
        `${person.label} concorda em ter a voz reconhecida?\n\nO áudio não é guardado; apenas uma ` +
          "impressão de voz fica neste computador, e pode ser apagada aqui.",
      );
      if (!agreed) return;
      void run(async () => {
        await api(`/participants/${person.id}/voice/start`, "POST", { consent: true });
        setRecording(person.id);
      });
    },
    [run],
  );

  return (
    <div className="columns">
      <section>
        <h2>Quem está na mesa</h2>
        <form onSubmit={(e) => { e.preventDefault(); void add(); }}>
          <select aria-label="Papel na mesa" value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="jogador">jogador</option>
            <option value="mestre">mestre</option>
          </select>
          <input
            aria-label="Nome da pessoa"
            value={form.player_name}
            onChange={(e) => setForm({ ...form, player_name: e.target.value })}
            placeholder="Nome da pessoa"
          />
          {form.role === "jogador" && (
            <input
              aria-label="Nome do personagem"
              value={form.character_name}
              onChange={(e) => setForm({ ...form, character_name: e.target.value })}
              placeholder="Nome do personagem"
            />
          )}
          <button className="primary" disabled={!form.player_name.trim() && !form.character_name.trim()}>
            Adicionar
          </button>
        </form>
        {people.length === 0 && <p className="empty">Ninguém cadastrado. Adicione quem vai jogar.</p>}
        {people.map((p) => (
          <article key={p.id} className="person">
            <Crest name={p.label} />
            <div className="person-text">
              <strong>{p.label}</strong>
              <small>{p.role} · {p.has_voice ? `voz cadastrada (${p.samples} amostra${p.samples > 1 ? "s" : ""})` : "sem voz cadastrada"}</small>
            </div>
            <span className="person-actions">
              {recording === p.id ? (
                <button className="stop" onClick={() => run(() => api("/participants/voice/stop", "POST"))}>
                  Parar e salvar voz
                </button>
              ) : (
                <button disabled={status !== "off"} onClick={() => record(p)}>
                  {p.has_voice ? "Gravar mais" : "Gravar voz"}
                </button>
              )}
              <button
                className="quiet"
                onClick={() => {
                  if (window.confirm(`Remover ${p.label} e apagar a impressão de voz?`)) {
                    void run(async () => {
                      await api(`/participants/${p.id}`, "DELETE");
                      reload();
                    });
                  }
                }}
              >
                remover
              </button>
            </span>
          </article>
        ))}
        {status === "transcribing" && <p role="status">Analisando a voz…</p>}
      </section>
      <section>
        <h2>Como cadastrar a voz</h2>
        <p>
          Cada pessoa clica em <strong>Gravar voz</strong> e fala por 10 a 15 segundos, sozinha, no
          mesmo microfone e lugar onde vai jogar. Pode ler:
        </p>
        <blockquote>{PHRASE}</blockquote>
        <p className="hint">
          Falas muito curtas, pessoas falando ao mesmo tempo e vozes parecidas podem ser confundidas
          ou ficar como "Mesa". Na tela Mesa, corrija quem falou: o app aprende com a correção.
        </p>
      </section>
    </div>
  );
}
