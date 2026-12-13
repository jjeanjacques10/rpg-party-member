import { useState } from "react";
import { api, ApiError, readResponse } from "../api";
import type { Run } from "../App";

type Draft = { name: string; files: Record<string, string>; missing: string[]; warnings: string[] };

const LABELS: Record<string, string> = {
  "character.yaml": "Ficha (nome, chamada, voz, atributos)",
  "personality.md": "Personalidade",
  "background.md": "História",
  "inventory.yaml": "Inventário",
  "abilities.yaml": "Habilidades",
  "memories/inicio.yaml": "Lembranças iniciais",
};

type Props = { run: Run; provider: string; onSaved: () => void };

export function ImportSheet({ run, provider, onSaved }: Props) {
  const [file, setFile] = useState<File | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [working, setWorking] = useState(false);
  const [message, setMessage] = useState("");

  const read = () =>
    run(async () => {
      if (!file) return;
      setWorking(true);
      setMessage("");
      try {
        const response = await fetch(`/api/character/import?filename=${encodeURIComponent(file.name)}`, {
          method: "POST",
          headers: { "Content-Type": "application/octet-stream" },
          body: file,
        });
        setDraft(await readResponse<Draft>(response));
      } finally {
        setWorking(false);
      }
    });

  const save = (overwrite: boolean): Promise<void> =>
    run(async () => {
      if (!draft) return;
      try {
        const result = await api<{ activated: boolean }>("/characters", "POST", {
          files: draft.files,
          overwrite,
        });
        setDraft(null);
        setMessage(
          result.activated
            ? "Personagem salvo e em uso."
            : "Personagem salvo. Encerre a sessão e escolha-o em Configuração.",
        );
        onSaved();
      } catch (error) {
        const exists = error instanceof ApiError && error.status === 409 && !overwrite;
        if (!exists) throw error;
        const agreed = window.confirm(
          `${error.message}\n\nSubstituir a ficha e as lembranças iniciais? A versão atual vai para data/backups.`,
        );
        if (agreed) await save(true);
      }
    });

  return (
    <section className="import">
      <h2>Importar ficha</h2>
      <p className="hint">
        PDF, foto, Word, planilha ou texto, lido uma vez pelo LLM
        {provider === "anthropic" && " (enviado à API da Anthropic)"}
        {provider === "claude-code" && " (enviado ao Claude pelo seu plano)"}
        {provider === "ollama" && " local"}.
        {provider === "ollama" && (
          <> <strong>Fotos e PDFs escaneados são enviados ao Claude.</strong></>
        )}{" "}
        Nada é salvo antes da sua revisão.
      </p>
      <div className="row start">
        <input
          type="file"
          aria-label="Arquivo da ficha"
          accept=".pdf,.png,.jpg,.jpeg,.webp,.heic,.heif,.docx,.xlsx,.txt,.md,.yaml,.yml,.json,.csv"
          onChange={(e) => setFile(e.target.files?.[0] ?? null)}
        />
        <button className="primary" disabled={!file || working} onClick={read}>
          {working ? "Lendo a ficha…" : "Ler ficha"}
        </button>
        <span role="status">{message}</span>
      </div>
      {draft && (
        <>
          <h2>Revise antes de salvar: {draft.name || "sem nome"}</h2>
          {draft.warnings.map((w) => <p key={w} className="error">{w}</p>)}
          {draft.missing.length > 0 && (
            <p className="error">Não encontrado na ficha: {draft.missing.join(", ")}.</p>
          )}
          {Object.entries(draft.files).map(([name, text]) => (
            <label key={name}>
              {LABELS[name] ?? name}
              <textarea
                rows={Math.min(14, Math.max(3, text.split("\n").length + 1))}
                value={text}
                onChange={(e) => setDraft({ ...draft, files: { ...draft.files, [name]: e.target.value } })}
              />
            </label>
          ))}
          <div className="row start">
            <button className="primary" onClick={() => void save(false)}>Salvar e usar</button>
            <button onClick={() => setDraft(null)}>Descartar</button>
          </div>
        </>
      )}
    </section>
  );
}
