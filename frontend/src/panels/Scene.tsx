import { api, type State } from "../api";
import type { Run } from "../App";
import { Quill } from "../ornaments";

type Props = { state: State | null; run: Run; narrate: () => void; draft: string };

/** O que o personagem esta vendo: narrado por voz (tecla N) ou digitado. */
export function Scene({ state, run, narrate, draft }: Props) {
  const session = state?.session;
  const status = state?.status.scene ?? "off";
  const recording = status === "recording";

  return (
    <section className={recording ? "scene recording" : "scene"} aria-labelledby="scene-title">
      <h2 id="scene-title">Cena</h2>
      <div className="row start">
        <button
          className={recording ? "stop" : "strong"}
          disabled={!session || status === "transcribing"}
          onClick={narrate}
        >
          <Quill />
          {recording ? "Parar e usar" : "Narrar cena"} <kbd>N</kbd>
        </button>
        {recording && <strong className="rec" role="status">● Gravando… descreva o que o personagem vê (até 2 min; Esc descarta)</strong>}
        {status === "transcribing" && <span role="status">Transcrevendo a cena…</span>}
        {status === "off" && <span className="hint">Não gasta tokens: o texto entra no contexto da próxima fala.</span>}
      </div>
      {recording && (
        <p className="line draft live-scene" aria-live="off">
          {draft ? `${draft}…` : "Pode falar, o texto aparece aqui."}
        </p>
      )}
      {session && (
        <label>
          O que {state?.character} está vendo agora
          <textarea
            key={`${session.id}:${session.situation}`}
            rows={4}
            defaultValue={session.situation}
            placeholder="Narre por voz ou escreva a cena aqui"
            onBlur={(e) => {
              if (e.target.value !== session.situation) {
                void run(() => api(`/sessions/${session.id}`, "PATCH", { situation: e.target.value }));
              }
            }}
          />
        </label>
      )}
    </section>
  );
}
