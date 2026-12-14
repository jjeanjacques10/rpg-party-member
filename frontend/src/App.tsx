import { useCallback, useEffect, useRef, useState } from "react";
import { api, type Participant } from "./api";
import { Campaign } from "./panels/Campaign";
import { Character } from "./panels/Character";
import { DiceOverlay } from "./panels/DiceOverlay";
import { People } from "./panels/People";
import { StatusBand } from "./panels/StatusBand";
import { Settings } from "./panels/Settings";
import { Table } from "./panels/Table";
import { Usage } from "./panels/Usage";
import { Bubble, Emblem, NAV_ICONS } from "./ornaments";
import { applyTheme, currentTheme } from "./theme";
import { useLive } from "./useLive";

const TABS = ["Mesa", "Participantes", "Personagem", "Campanha", "Configuração", "Consumo"] as const;

const LABELS: Record<string, string> = {
  off: "desligado", listening: "OUVINDO", paused: "pausado", idle: "pronto",
  loading: "carregando modelo", transcribing: "transcrevendo", thinking: "pensando",
  speaking: "falando", error: "erro",
};

export type Run = (action: () => Promise<unknown>) => Promise<void>;

export function App() {
  const live = useLive();
  const [tab, setTab] = useState<(typeof TABS)[number]>("Mesa");
  const [error, setError] = useState("");
  const [summarize, setSummarize] = useState(false);
  const [dismissed, setDismissed] = useState(""); // aviso do servidor que a pessoa ja fechou
  const { state } = live;
  const [theme, setTheme] = useState(currentTheme);
  const toggleTheme = () => {
    const next = theme === "dark" ? "light" : "dark";
    applyTheme(next, true);
    setTheme(next);
  };
  const serverError = state?.status.error ?? "";
  useEffect(() => {
    if (!serverError) setDismissed("");
  }, [serverError]);

  const run: Run = useCallback(async (action) => {
    setError("");
    try {
      await action();
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const [people, setPeople] = useState<Participant[]>([]);
  const loadPeople = useCallback(() => void api<Participant[]>("/participants").then(setPeople), []);
  useEffect(() => loadPeople(), [loadPeople]);

  const inSession = !!state?.session;
  const listening = state?.status.mic === "listening";
  const recording = state?.status.scene === "recording" || state?.status.voice === "recording" || state?.status.story === "recording";

  // O menu da sessao fecha ao clicar fora.
  const menu = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: PointerEvent) => {
      if (menu.current && !menu.current.contains(event.target as Node)) menu.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    return () => document.removeEventListener("pointerdown", close);
  }, []);

  const consented = useRef(false);
  const scene = state?.status.scene ?? "off";

  const dictating = state?.status.story ?? "off";

  // Ditar a aventura usa o mesmo aviso de microfone da narracao.
  const dictate = useCallback(() => {
    if (dictating === "transcribing") return;
    if (dictating === "recording") {
      void run(() => api("/story/dictate/stop", "POST"));
      return;
    }
    if (!listening && !consented.current) {
      consented.current = window.confirm(
        "Ditar a aventura?\n\nO microfone fica ligado só até você parar. Confirme que quem " +
          "está perto sabe. O áudio é transcrito neste computador e não é guardado.",
      );
      if (!consented.current) return;
    }
    void run(() => api("/story/dictate/start", "POST", { consent: true }));
  }, [dictating, listening, run]);

  const narrate = useCallback(() => {
    if (!inSession || scene === "transcribing" || dictating !== "off") return; // nao perde o ditado
    if (scene === "recording") {
      void run(() => api("/scene/stop", "POST"));
      return;
    }
    // Com a escuta ligada a mesa ja consentiu; senao pergunta uma vez por visita.
    if (!listening && !consented.current) {
      consented.current = window.confirm(
        "Gravar a narração da cena?\n\nO microfone fica ligado só até você parar. Confirme que quem " +
          "está na mesa sabe. O áudio é transcrito neste computador e não é guardado.",
      );
      if (!consented.current) return;
    }
    void run(() => api("/scene/start", "POST", { consent: true }));
  }, [inSession, scene, dictating, listening, run]);

  // Atalhos: C chama o personagem, N narra a cena, Esc cancela.
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      const target = event.target as HTMLElement;
      if (event.key === "Escape") void run(() => api("/cancel", "POST"));
      if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return;
      if (event.metaKey || event.ctrlKey || event.repeat || !inSession) return;
      if (event.key.toLowerCase() === "c") void run(() => api("/activate", "POST", {}));
      if (event.key.toLowerCase() === "n") narrate();
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [run, inSession, narrate]);

  const listen = () => {
    const agreed = window.confirm(
      "Ligar o microfone?\n\nConfirme que TODAS as pessoas na mesa sabem que o áudio será " +
        "transcrito neste computador. O áudio não é gravado nem enviado para a nuvem; o texto " +
        "relevante vai para o LLM somente quando o personagem é chamado.",
    );
    if (agreed) void run(() => api("/listen/start", "POST", { consent: true }));
  };

  const end = () => {
    if (!window.confirm("Encerrar a sessão?")) return;
    void run(async () => {
      const result = await api<{ warning: string }>("/session/end", "POST", { summarize });
      if (result.warning) setError(result.warning);
    });
  };

  // Falha de verdade e uma coisa; aviso de reserva ("usei o modelo local") e outra.
  const failed = state?.status.llm === "error" || state?.status.stt === "error";
  const shownError = error || (serverError !== dismissed ? serverError : "");
  const warning = !error && !failed;
  const name = state?.character ?? "…";

  return (
    <div className="app">
      <nav className="side" aria-label="Seções">
        <div className="brand">
          <Emblem />
          <div>
            <h1>{name}</h1>
            <p>jogador artificial</p>
          </div>
        </div>
        <ul className="nav">
          {TABS.map((tabName) => (
            <li key={tabName}>
              <button aria-current={tab === tabName ? "page" : undefined} onClick={() => setTab(tabName)}>
                {NAV_ICONS[tabName]}
                <span>{tabName}</span>
              </button>
            </li>
          ))}
        </ul>
        <button className="quiet theme" onClick={toggleTheme}>
          {theme === "dark" ? "Tema claro" : "Tema escuro"}
        </button>
      </nav>

      <main className="main">
        <div className="top">
          <StatusBand state={state} connected={live.connected} heard={live.heard} />
          <div className="session-controls">
          {!inSession ? (
            <button className="primary" onClick={() => run(() => api("/session/start", "POST"))}>
              Iniciar sessão
            </button>
          ) : (
            <>
              {listening ? (
                <button onClick={() => run(() => api("/listen/pause", "POST"))}>Pausar escuta</button>
              ) : (
                <button className="strong" onClick={listen}>Ligar escuta</button>
              )}
              <button
                className={state?.perceiving ? "" : "active"}
                aria-pressed={!state?.perceiving}
                title="Use quando o personagem não está presente na cena ou a conversa é fora do jogo"
                onClick={() => run(() => api("/perception", "POST", { perceiving: !state?.perceiving }))}
              >
                {state?.perceiving ? "Fora de cena" : "Voltar à cena"}
              </button>
              <details
                className="session-menu"
                ref={menu}
                onKeyDown={(e) => {
                  if (e.key !== "Escape" || !menu.current?.open) return;
                  e.stopPropagation(); // fecha o menu sem interromper o personagem
                  menu.current.open = false;
                  menu.current.querySelector("summary")?.focus();
                }}
              >
                <summary>Sessão</summary>
                <div>
                  <label className="inline">
                    <input type="checkbox" checked={summarize} onChange={(e) => setSummarize(e.target.checked)} />
                    gerar resumo (usa o LLM)
                  </label>
                  <button onClick={end}>Encerrar sessão</button>
                </div>
              </details>
            </>
          )}
          </div>
        </div>
        <div aria-live="polite">
          {state?.hand && (
            <div className="hand">
              <Bubble />
              <span className="hand-text">
                <strong>{state.character} quer falar</strong> {state.hand}
              </span>
              <button className="primary" disabled={recording} onClick={() => run(() => api("/activate", "POST", {}))}>
                Ouvir <kbd>C</kbd>
              </button>
              <button onClick={() => run(() => api("/hand/dismiss", "POST"))}>Agora não</button>
            </div>
          )}
        </div>
        {shownError && (
          <div className={warning ? "notice warning" : "notice"} role={warning ? "status" : "alert"}>
            <p>
              <strong>{warning ? "Aviso:" : "Erro:"}</strong> {shownError}
            </p>
            <button
              onClick={() => {
                setError("");
                setDismissed(serverError);
              }}
            >
              Fechar
            </button>
          </div>
        )}
        {tab === "Mesa" && <Table live={live} run={run} people={people} narrate={narrate} />}
        {/* sempre montadas: trocar de aba nao perde a gravacao de voz nem a importacao */}
        <div className="view" hidden={tab !== "Participantes"}>
          <People state={state} run={run} people={people} reload={loadPeople} />
        </div>
        <div className="view" hidden={tab !== "Personagem"}>
          <Character run={run} name={state?.character ?? ""} provider={state?.llm.provider ?? ""} />
        </div>
        {(tab === "Campanha" || tab === "Configuração" || tab === "Consumo") && (
          <div className="view">
            {tab === "Campanha" && (
              <Campaign key={state?.session?.id ?? 0} session={state?.session ?? null} run={run} live={live} dictate={dictate} />
            )}
            {tab === "Configuração" && <Settings run={run} />}
            {tab === "Consumo" && <Usage version={live.version} />}
          </div>
        )}
      </main>

      <footer className="colophon">
        Transcrição: {LABELS[state?.status.stt ?? "idle"]} · Voz: {LABELS[state?.status.tts ?? "idle"]} · LLM:{" "}
        {state?.llm.model}
      </footer>
      <DiceOverlay batch={live.rolls} />
    </div>
  );
}
