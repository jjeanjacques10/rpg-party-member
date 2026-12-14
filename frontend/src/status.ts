import type { State } from "./api";

export type Kind =
  | "offline" | "nosession" | "recording" | "working" | "speaking" | "thinking"
  | "heard" | "offscene" | "error" | "listening" | "paused" | "off";

export type Status = {
  kind: Kind;
  icon: string;
  title: string;
  detail: string;
  timed: boolean; // mostrar ha quanto tempo esta assim
};

const make = (kind: Kind, icon: string, title: string, detail = "", timed = false): Status => ({
  kind, icon, title, detail, timed,
});

/** O estado mais importante agora, em ordem de prioridade. */
export function describe(state: State | null, connected: boolean, heard: string): Status {
  if (!connected || !state) {
    return make("offline", "⚠", "Sem conexão", "Não dá para saber o que o app está fazendo.");
  }
  const { status, character } = state;
  const away = state.perceiving ? "" : "fora de cena";
  if (status.scene === "recording") return make("recording", "⏺", "Gravando a cena", "Aperte N para usar, Esc para descartar.", true);
  if (status.voice === "recording") return make("recording", "⏺", "Gravando uma voz", "", true);
  if (status.story === "recording") return make("recording", "⏺", "Gravando a história", "Esc descarta.", true);
  if (status.story === "transcribing") return make("working", "…", "Transcrevendo a história");
  if (status.scene === "transcribing") return make("working", "…", "Transcrevendo a cena");
  if (status.voice === "transcribing") return make("working", "…", "Analisando a voz");
  if (!state.session) return make("nosession", "○", "Sem sessão", "Clique em Iniciar sessão.");
  if (status.tts === "speaking") return make("speaking", "▶", `${character} está falando`, away || "Esc interrompe.");
  if (status.llm === "thinking") {
    return make("thinking", "◐", `${character} está pensando`, heard ? `Ouvi: “${heard}”` : away, true);
  }
  if (heard) return make("heard", "!", "Ouvi meu nome", "Pode perguntar.");
  if (status.llm === "error" || status.stt === "error") {
    return make("error", "⚠", "Algo falhou", status.error);
  }
  if (!state.perceiving) {
    return make("offscene", "⊘", "Fora de cena", `${character} não acompanha a história agora. “Chamar” ainda responde.`);
  }
  if (status.mic === "listening") {
    const loading = status.stt === "loading" ? "Carregando a transcrição…" : `Diga “${character}” para chamar.`;
    return make("listening", "●", "Ouvindo", loading);
  }
  if (status.mic === "paused") {
    const saving = status.campaign === "saving" ? "Guardando as novidades na campanha…" : "";
    return make("paused", "⏸", "Escuta pausada", saving || (status.campaign === "saved" ? "Campanha atualizada." : ""));
  }
  return make("off", "○", "Escuta desligada", "Clique em Ligar escuta.");
}

/** O microfone esta aberto: escuta ligada, narracao ou cadastro de voz. */
export function micOpen(state: State | null): boolean {
  const s = state?.status;
  return !!s && (s.mic === "listening" || s.scene === "recording" || s.voice === "recording" || s.story === "recording");
}

export const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
