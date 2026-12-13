import { api, type State } from "../api";
import type { Run } from "../App";

/** Aparece junto aos botoes enquanto a cena e narrada, com o rascunho do que esta sendo dito. */
export function SceneStatus({ state, draft }: { state: State | null; draft: string }) {
  const status = state?.status.scene ?? "off";
  if (status === "off") return null;
  return (
    <div className="scene-live">
      {status === "transcribing" ? (
        <p role="status">Transcrevendo a cena…</p>
      ) : (
        <>
          <strong className="rec" role="status">● Gravando a cena (até 2 min; N usa, Esc descarta)</strong>
          <p className="line draft live-scene" aria-live="off">
            {draft ? `${draft}…` : "Pode falar, o texto aparece aqui."}
          </p>
        </>
      )}
    </div>
  );
}

/** O que o personagem esta vendo: preenchido pela narracao ou digitado. */
export function SceneText({ state, run }: { state: State | null; run: Run }) {
  const session = state?.session;
  if (!session) return null;
  return (
    <label className="scene-text">
      O que {state?.character} está vendo agora
      <textarea
        key={`${session.id}:${session.situation}`}
        rows={2}
        defaultValue={session.situation}
        placeholder="Narre por voz (N) ou escreva a cena aqui; não gasta tokens"
        onBlur={(e) => {
          if (e.target.value !== session.situation) {
            void run(() => api(`/sessions/${session.id}`, "PATCH", { situation: e.target.value }));
          }
        }}
      />
    </label>
  );
}
