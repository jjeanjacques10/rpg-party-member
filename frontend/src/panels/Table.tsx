import { useEffect, useRef, useState } from "react";
import { api, type Interaction, type Participant } from "../api";
import type { Run } from "../App";
import type { useLive } from "../useLive";
import { Combat } from "./Combat";
import { InScene, who, type Member } from "./InScene";
import { SceneStatus, SceneText } from "./Scene";
import { D20, Emblem, Eye, Quill, Stop } from "../ornaments";

const SEGMENTS = [
  ["conversa", "Conversa"],
  ["combate", "Combate"],
  ["cena", "Cena"],
] as const;

type Props = {
  live: ReturnType<typeof useLive>;
  run: Run;
  people: Participant[];
  narrate: () => void;
};

const meta = (a: Interaction) =>
  `${(a.latency_ms / 1000).toFixed(1)} s${a.cost_usd ? ` · US$ ${a.cost_usd.toFixed(4)}` : ""}`;

export function Table({ live, run, people, narrate }: Props) {
  const { state, utterances, version, draft, heard, reload } = live;
  const [question, setQuestion] = useState("");
  const [speech, setSpeech] = useState("");
  const [answers, setAnswers] = useState<Interaction[]>([]);
  const box = useRef<HTMLDivElement>(null);
  const atBottom = useRef(true); // so acompanha se a pessoa nao subiu para ler
  const [open, setOpen] = useState<number | null>(null); // fala com as acoes abertas
  const [editing, setEditing] = useState<{ id: number; text: string } | null>(null);
  const [showOffGame, setShowOffGame] = useState(false);
  const [party, setParty] = useState<Member[]>([]);
  const [seg, setSeg] = useState<(typeof SEGMENTS)[number][0]>("conversa"); // so em janela estreita
  const hidden = utterances.filter((u) => u.off_game).length;
  const lines = showOffGame ? utterances : utterances.filter((u) => !u.off_game);
  const inSession = !!state?.session;
  const name = state?.character ?? "O personagem";
  const thinking = state?.status.llm === "thinking";
  const busy = thinking || state?.status.tts === "speaking";
  const recording = state?.status.scene === "recording" || state?.status.voice === "recording";
  const narrating = state?.status.scene === "recording";
  const interruptible = busy || heard !== "" || state?.status.scene === "recording";

  useEffect(() => {
    void api<Interaction[]>("/interactions").then((list) => setAnswers(list.filter((i) => i.answer)));
  }, [version, state?.session?.id]);

  const lastId = lines.at(-1)?.id;
  useEffect(() => {
    if (atBottom.current && box.current) box.current.scrollTop = box.current.scrollHeight;
  }, [lastId, draft.speech]);

  // O grupo da as cores da transcricao, com o painel ligado ou nao.
  useEffect(() => {
    void api<Member[]>("/party").then(setParty);
  }, [state?.character, state?.session?.id, people, live.play?.state, live.monsters]);
  const colorOf = (speaker: string) => party.find((m) => m.speakers.includes(speaker))?.color;

  const call = () =>
    run(async () => {
      await api("/activate", "POST", { question });
      setQuestion("");
    });

  const say = () =>
    run(async () => {
      await api("/say", "POST", { text: speech });
      setSpeech("");
    });

  const correct = () =>
    run(async () => {
      const content = editing?.text.trim();
      if (!editing || !content) return;
      await api(`/utterances/${editing.id}`, "PATCH", { content });
      await reload();
      setEditing(null);
    });

  // Sem sessao a API devolve respostas antigas: nenhuma delas e a "atual".
  const latest = inSession ? answers[0] : undefined;
  const older = latest ? answers.slice(1) : answers;

  return (
    <div className="board" data-seg={seg}>
      <div className="col-talk">
        <section className="answer" aria-labelledby="answer-title">
          <header>
            <Emblem />
            <h2 id="answer-title">{name}</h2>
            <span className="role">última fala</span>
            {latest && <span className="time">{meta(latest)}</span>}
          </header>

          {thinking && <p className="thinking-note">{name} está pensando numa nova resposta…</p>}
          {latest ? (
            <figure className={thinking ? "latest stale" : "latest"} aria-live="polite">
              <blockquote key={latest.id}>{latest.answer}</blockquote>
              {latest.question && <figcaption>Pergunta: “{latest.question}”</figcaption>}
            </figure>
          ) : inSession ? (
            !thinking && <p className="empty">
              {name} ainda não falou nesta sessão. Diga o nome na mesa ou aperte <kbd>C</kbd>.
            </p>
          ) : (
            <ol className="steps">
              <li>Cadastre quem vai jogar na aba Participantes (opcional).</li>
              <li>Entrando numa aventura em andamento? Conte a história até agora na aba Campanha.</li>
              <li>Clique em Iniciar sessão.</li>
              <li>Ligue a escuta, ou simule falas pela caixa da transcrição.</li>
              <li>Chame {name} pelo nome ou pelo botão Chamar.</li>
            </ol>
          )}

          {older.length > 0 && (
            <details className="older">
              <summary>Respostas anteriores ({older.length})</summary>
              <div className="scroll">
                {older.map((a) => (
                  <blockquote key={a.id}>
                    {a.answer}
                    <small>{meta(a)}</small>
                  </blockquote>
                ))}
              </div>
            </details>
          )}
        </section>

        <div className="talk-actions">
          <div className="act-row">
            <button className="primary call" disabled={!inSession || busy || recording} onClick={call}>
              Chamar <kbd>C</kbd>
            </button>
            <button
              className={narrating ? "stop" : ""}
              disabled={!inSession || state?.status.scene === "transcribing"}
              onClick={narrate}
            >
              <Quill />
              {narrating ? "Usar cena" : "Narrar cena"} <kbd>N</kbd>
            </button>
            <button
              className={busy ? "halt" : ""}
              disabled={!inSession || !interruptible}
              onClick={() => run(() => api("/cancel", "POST"))}
            >
              <Stop />
              Interromper <kbd>Esc</kbd>
            </button>
          </div>
          <SceneStatus state={state} draft={live.draft.scene} />
          <form onSubmit={(e) => { e.preventDefault(); void call(); }}>
            <input
              value={question}
              onChange={(e) => setQuestion(e.target.value)}
              aria-label="Pergunta digitada direto ao personagem"
              placeholder="Pergunta direta ao personagem"
              disabled={!inSession}
            />
            <button disabled={!inSession || busy || recording || !question.trim()}>Perguntar</button>
          </form>
        </div>

        <div className="seg" role="group" aria-label="O que mostrar">
          {SEGMENTS.map(([key, label]) => (
            <button key={key} aria-pressed={seg === key} onClick={() => setSeg(key)}>
              {label}
            </button>
          ))}
        </div>

        <div className="pair">
          <Combat run={run} view={live.play} character={name} sessionId={state?.session?.id ?? null} />
          <div className="scene-col">
            <InScene
              run={run}
              enabled={!!state?.show_monsters}
              inSession={inSession}
              sightings={live.monsters}
              party={party}
            />
            {inSession && (
              <section className="seeing">
                <SceneText state={state} run={run} />
              </section>
            )}
          </div>
        </div>
      </div>

      <section className="log" aria-labelledby="log-title">
        <header>
          <h2 id="log-title">Transcrição</h2>
          {hidden > 0 && (
            <button className="quiet" aria-pressed={showOffGame} onClick={() => setShowOffGame(!showOffGame)}>
              {showOffGame ? "ocultar" : "mostrar"} {hidden} fora do jogo
            </button>
          )}
        </header>
        <div
          className="scroll"
          ref={box}
          onScroll={(e) => {
            const el = e.currentTarget;
            atBottom.current = el.scrollHeight - el.scrollTop - el.clientHeight < 40;
          }}
        >
          {lines.length === 0 && <p className="empty">Nada transcrito ainda.</p>}
          {lines.map((u) => {
            const color = colorOf(u.speaker);
            return (
            <div
              key={u.id}
              className={`line ${u.source} ${u.perceived && !u.off_game ? "" : "unseen"} ${color === undefined ? "" : "tinted"}`}
              style={color === undefined ? undefined : who(color)}
              onKeyDown={(e) => {
                if (e.key !== "Escape" || (editing?.id !== u.id && open !== u.id)) return;
                e.stopPropagation(); // fecha o menu sem interromper o personagem
                if (editing?.id === u.id) setEditing(null);
                else setOpen(null);
              }}
            >
              <span className="av" aria-hidden="true">
                {u.source === "dice" ? <D20 /> : u.source === "scene" ? <Eye /> : u.speaker === "Mesa" ? "?" : u.speaker.slice(0, 1)}
              </span>
              <div className="said">
              <strong>{u.source === "dice" ? "Dado" : u.speaker}</strong>
              {editing?.id === u.id ? (
                <form onSubmit={(e) => { e.preventDefault(); void correct(); }}>
                  <input
                    autoFocus
                    aria-label="Corrigir transcrição"
                    value={editing.text}
                    onChange={(e) => setEditing({ id: u.id, text: e.target.value })}
                  />
                  <button disabled={!editing.text.trim()}>Salvar</button>
                  <button type="button" onClick={() => setEditing(null)}>Cancelar</button>
                </form>
              ) : (
                <span>{u.content}</span>
              )}
              {!u.perceived && <small> (não presenciado)</small>}
              {u.off_game && <small> (fora do jogo)</small>}
              {u.source !== "character" && u.source !== "scene" && u.source !== "dice" && (
                <>
                  <button
                    className="more"
                    aria-expanded={open === u.id}
                    aria-label={`Ações da fala de ${u.speaker}`}
                    onClick={() => setOpen(open === u.id ? null : u.id)}
                  >
                    ⋯
                  </button>
                  {open === u.id && (
                    <span className="actions">
                      {people.length > 0 && (
                        <select
                          aria-label="Quem falou"
                          value={people.find((p) => p.label === u.speaker)?.id ?? ""}
                          onChange={(e) =>
                            run(async () => {
                              const participant_id = e.target.value ? Number(e.target.value) : null;
                              await api(`/utterances/${u.id}/speaker`, "PUT", { participant_id });
                              await reload();
                            })
                          }
                        >
                          <option value="">quem falou?</option>
                          {people.map((p) => <option key={p.id} value={p.id}>{p.label}</option>)}
                        </select>
                      )}
                      <button
                        onClick={() =>
                          run(async () => {
                            await api(`/utterances/${u.id}`, "PATCH", { perceived: !u.perceived });
                            await reload();
                          })
                        }
                      >
                        {u.perceived ? "o personagem não ouviu" : "o personagem ouviu"}
                      </button>
                      <button onClick={() => setEditing({ id: u.id, text: u.content })}>corrigir texto</button>
                      <button
                        onClick={() =>
                          run(async () => {
                            await api(`/utterances/${u.id}`, "PATCH", { off_game: !u.off_game });
                            await reload();
                          })
                        }
                      >
                        {u.off_game ? "é da aventura" : "é fora do jogo"}
                      </button>
                    </span>
                  )}
                </>
              )}
              </div>
            </div>
            );
          })}
          {draft.speech && (
            <div className="line draft">
              <span className="av" aria-hidden="true">…</span>
              <div className="said">
                <strong>Ouvindo agora</strong>
                <span>{draft.speech}…</span>
              </div>
            </div>
          )}
        </div>
        <form onSubmit={(e) => { e.preventDefault(); void say(); }}>
          <input
            value={speech}
            onChange={(e) => setSpeech(e.target.value)}
            aria-label="Simular uma fala da mesa"
            placeholder="Simular uma fala da mesa"
            disabled={!inSession}
          />
          <button disabled={!inSession || !speech.trim()}>Enviar fala</button>
        </form>
      </section>
    </div>
  );
}
