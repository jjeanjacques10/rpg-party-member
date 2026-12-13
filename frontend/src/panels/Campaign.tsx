import { useCallback, useEffect, useState } from "react";
import { api, type GameSession, type Memory } from "../api";
import type { Run } from "../App";

const SCOPES = { session: "sessão", long: "longo prazo", personal: "pessoal" } as const;
const KNOWLEDGE = {
  character: "o personagem sabe",
  player: "só o jogador sabe",
  unknown: "o personagem desconhece",
} as const;
const CATEGORIES: Record<string, string> = {
  event: "acontecimento", npc: "NPC", quest: "missão", clue: "pista", relationship: "relacionamento",
  location: "local", secret: "segredo", decision: "decisão", promise: "promessa", opinion: "opinião",
  conflict: "conflito", evolution: "evolução",
};
const EMPTY = { title: "", content: "", scope: "long", category: "event", knowledge: "character", importance: 3 };
const FIELDS = [
  ["situation", "Cena atual (o que o personagem vê)"],
  ["location", "Local do grupo"],
  ["npcs", "NPCs envolvidos"],
  ["pending", "Problemas pendentes"],
  ["summary", "Resumo"],
] as const;

/** O que aconteceu antes: vai junto em toda fala do personagem. */
function StorySoFar({ run }: { run: Run }) {
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");

  useEffect(() => {
    void api<{ text: string }>("/story").then((story) => {
      setSaved(story.text);
      setText(story.text);
    });
  }, []);

  return (
    <form
      className="stack"
      onSubmit={(e) => {
        e.preventDefault();
        void run(async () => {
          await api("/story", "PUT", { text });
          setSaved(text);
        });
      }}
    >
      <h2>História até agora</h2>
      <textarea
        aria-label="História até agora"
        rows={8}
        maxLength={6000}
        value={text}
        disabled={saved === null}
        onChange={(e) => setText(e.target.value)}
        placeholder="Para entrar numa aventura em andamento: o que já aconteceu, quem é quem, o objetivo do grupo e como o personagem chegou."
      />
      <p className="hint">
        {text.length}/6000 · escreva só o que o personagem pode saber. Quanto maior, mais tokens por fala.
      </p>
      <div className="row">
        <button className="primary" disabled={saved === null || text === saved}>
          {text === saved && saved ? "Salva" : "Salvar história"}
        </button>
      </div>
    </form>
  );
}

export function Campaign({ session, run }: { session: GameSession | null; run: Run }) {
  const [memories, setMemories] = useState<Memory[]>([]);
  const [search, setSearch] = useState("");
  const [form, setForm] = useState<Omit<Memory, "id"> | Memory>(EMPTY as Omit<Memory, "id">);
  const [sessions, setSessions] = useState<GameSession[]>([]);

  const load = useCallback(async () => {
    setMemories(await api<Memory[]>(`/memories?search=${encodeURIComponent(search)}`));
    setSessions(await api<GameSession[]>("/sessions"));
  }, [search]);

  useEffect(() => {
    void load();
  }, [load]);

  const save = () =>
    run(async () => {
      if ("id" in form) await api(`/memories/${form.id}`, "PATCH", form);
      else await api("/memories", "POST", form);
      setForm(EMPTY as Omit<Memory, "id">);
      await load();
    });

  const set = (key: keyof Memory, value: string | number) => setForm({ ...form, [key]: value });

  return (
    <div className="columns">
      <section>
        <StorySoFar run={run} />
        <h2>Estado da aventura</h2>
        {session ? (
          FIELDS.map(([key, label]) => (
            <label key={key}>
              {label}
              <textarea
                key={session[key]}
                rows={key === "summary" ? 4 : 2}
                defaultValue={session[key]}
                onBlur={(e) => {
                  if (e.target.value !== session[key]) {
                    void run(() => api(`/sessions/${session.id}`, "PATCH", { [key]: e.target.value }));
                  }
                }}
              />
            </label>
          ))
        ) : (
          <p className="empty">Inicie uma sessão para editar.</p>
        )}
        <h2>Sessões</h2>
        {sessions.map((s) => (
          <article key={s.id}>
            <header className="row">
              <strong>
                Sessão {s.id} · {new Date(s.started_at).toLocaleDateString("pt-BR")}
                {s.ended_at ? "" : " (aberta)"}
              </strong>
              <button
                className="quiet"
                onClick={() => {
                  if (window.confirm(`Apagar para sempre a transcrição e as memórias da sessão ${s.id}?`)) {
                    void run(async () => {
                      await api(`/sessions/${s.id}`, "DELETE");
                      await load();
                    });
                  }
                }}
              >
                apagar
              </button>
            </header>
            {s.summary && <p>{s.summary}</p>}
          </article>
        ))}
      </section>
      <section>
        <h2>{"id" in form ? "Corrigir memória" : "Registrar acontecimento ou memória"}</h2>
        <form className="stack" onSubmit={(e) => { e.preventDefault(); void save(); }}>
          <input aria-label="Título" value={form.title} onChange={(e) => set("title", e.target.value)} placeholder="Título" required />
          <textarea aria-label="O que aconteceu" value={form.content} onChange={(e) => set("content", e.target.value)} placeholder="O que aconteceu" rows={3} required />
          <div className="row">
            <select aria-label="Duração" value={form.scope} onChange={(e) => set("scope", e.target.value)}>
              {Object.entries(SCOPES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select aria-label="Categoria" value={form.category} onChange={(e) => set("category", e.target.value)}>
              {Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select aria-label="Quem sabe" value={form.knowledge} onChange={(e) => set("knowledge", e.target.value)}>
              {Object.entries(KNOWLEDGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
            </select>
            <select aria-label="Importância" value={form.importance} onChange={(e) => set("importance", Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>importância {n}</option>)}
            </select>
          </div>
          <div className="row">
            <button className="primary">Salvar</button>
            {"id" in form && <button type="button" onClick={() => setForm(EMPTY as Omit<Memory, "id">)}>Cancelar</button>}
          </div>
        </form>
        <h2>Memórias</h2>
        <input type="search" aria-label="Buscar memórias" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Buscar…" />
        {memories.map((m) => (
          <article key={m.id} className={m.knowledge === "character" ? "" : "unseen"}>
            <header className="row">
              <strong>{m.title}</strong>
              <span>
                <button className="quiet" onClick={() => setForm(m)}>editar</button>
                <button
                  className="quiet"
                  onClick={() => {
                    if (window.confirm(`Excluir a memória "${m.title}"?`)) {
                      void run(async () => {
                        await api(`/memories/${m.id}`, "DELETE");
                        await load();
                      });
                    }
                  }}
                >
                  excluir
                </button>
              </span>
            </header>
            <p>{m.content}</p>
            <small>{SCOPES[m.scope]} · {CATEGORIES[m.category] ?? m.category} · {KNOWLEDGE[m.knowledge]}</small>
          </article>
        ))}
      </section>
    </div>
  );
}
