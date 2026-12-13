import { useEffect, useState } from "react";
import { api, type Memory } from "../api";
import type { Run } from "../App";
import type { useLive } from "../useLive";
import { CATEGORIES, KNOWLEDGE } from "./Campaign";

type Draft = Pick<Memory, "scope" | "category" | "knowledge" | "title" | "content" | "importance">;
type Proposal = { story: string; memories: (Draft & { keep: boolean })[] };

type Props = {
  run: Run;
  live: ReturnType<typeof useLive>;
  dictate: () => void;
  onSaved: () => Promise<void>;
};

/** O que aconteceu antes: contado por voz ou texto, organizado pela IA e revisado antes de salvar. */
export function StorySoFar({ run, live, dictate, onSaved }: Props) {
  const { told, setTold, draft, state } = live;
  const [saved, setSaved] = useState<string | null>(null);
  const [text, setText] = useState("");
  const [proposal, setProposal] = useState<Proposal | null>(null);
  const [working, setWorking] = useState(false);
  const recording = state?.status.story === "recording";
  const transcribing = state?.status.story === "transcribing";

  useEffect(() => {
    void api<{ text: string }>("/story").then((story) => {
      setSaved(story.text);
      setText(story.text);
    });
  }, []);

  const saveStory = async (value: string) => {
    await api("/story", "PUT", { text: value });
    setSaved(value);
    setText(value);
  };

  const organize = () => {
    setWorking(true);
    void run(async () => {
      const result = await api<Proposal>("/story/organize", "POST", { text: told });
      setProposal({ story: result.story, memories: result.memories.map((m) => ({ ...m, keep: true })) });
    }).finally(() => setWorking(false));
  };

  const change = (index: number, patch: Partial<Proposal["memories"][number]>) =>
    setProposal((p) => p && { ...p, memories: p.memories.map((m, i) => (i === index ? { ...m, ...patch } : m)) });

  const accept = () =>
    run(async () => {
      if (!proposal) return;
      if (proposal.story.trim()) await saveStory(proposal.story.trim());
      // uma por vez: se uma falhar, as que entraram saem da lista e nao se repetem
      for (const memory of proposal.memories.filter((m) => m.keep)) {
        const { keep, ...body } = memory;
        await api("/memories", "POST", body);
        setProposal((p) => p && { ...p, memories: p.memories.filter((m) => m !== memory) });
      }
      setProposal(null);
      setTold("");
      await onSaved();
    });

  const kept = proposal?.memories.filter((m) => m.keep).length ?? 0;

  return (
    <div className="stack">
      <h2>História até agora</h2>
      <label>
        Conte a aventura do seu jeito, falando ou escrevendo
        <textarea
          rows={5}
          maxLength={20000}
          value={told}
          onChange={(e) => setTold(e.target.value)}
          placeholder="Ex.: a gente saiu de Pedravale, o prefeito pediu pra procurar os mineradores, o Borin não sabe que o mercador é espião…"
        />
      </label>
      {recording && (
        <p className="line draft" role="status">
          ● {draft.story ? `${draft.story}…` : "Pode falar (até 5 min)."}
        </p>
      )}
      <div className="row">
        <button className={recording ? "stop" : "strong"} disabled={transcribing || working} onClick={dictate}>
          {recording ? "Parar ditado" : transcribing ? "Transcrevendo…" : "Ditar"}
        </button>
        <button className="primary" disabled={working || recording || transcribing || told.trim().length < 10} onClick={organize}>
          {working ? "Organizando…" : "Organizar com IA"}
        </button>
      </div>

      {proposal && (
        <div className="proposal">
          <h3>Revise antes de salvar</h3>
          <label>
            Nova história
            <textarea
              rows={8}
              maxLength={6000}
              value={proposal.story}
              onChange={(e) => setProposal({ ...proposal, story: e.target.value })}
            />
          </label>
          <h3>Acontecimentos e memórias ({kept})</h3>
          {proposal.memories.map((m, i) => (
            <article key={i} className={m.keep ? "" : "skip"}>
              <label className="inline">
                <input type="checkbox" checked={m.keep} onChange={(e) => change(i, { keep: e.target.checked })} />
                registrar
              </label>
              <input aria-label="Título" value={m.title} onChange={(e) => change(i, { title: e.target.value })} />
              <textarea aria-label="O que aconteceu" rows={2} value={m.content} onChange={(e) => change(i, { content: e.target.value })} />
              <div className="row">
                <select aria-label="Categoria" value={m.category} onChange={(e) => change(i, { category: e.target.value })}>
                  {Object.entries(CATEGORIES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
                <select aria-label="Quem sabe" value={m.knowledge} onChange={(e) => change(i, { knowledge: e.target.value as Memory["knowledge"] })}>
                  {Object.entries(KNOWLEDGE).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
                </select>
              </div>
            </article>
          ))}
          <div className="row">
            <button className="primary" disabled={proposal.memories.some((m) => m.keep && (!m.title.trim() || !m.content.trim()))} onClick={accept}>
              Salvar história{kept > 0 && ` e ${kept} ${kept === 1 ? "registro" : "registros"}`}
            </button>
            <button onClick={() => setProposal(null)}>Descartar</button>
          </div>
        </div>
      )}

      <label>
        História salva (vai junto em toda fala)
        <textarea
          rows={7}
          maxLength={6000}
          value={text}
          disabled={saved === null}
          onChange={(e) => setText(e.target.value)}
        />
      </label>
      <p className="hint">
        {text.length}/6000 · só o que o personagem pode saber. Quanto maior, mais tokens por fala.
      </p>
      <div className="row">
        <button disabled={saved === null || text === saved} onClick={() => run(() => saveStory(text))}>
          {text === saved && saved ? "Salva" : "Salvar edição"}
        </button>
      </div>
    </div>
  );
}
