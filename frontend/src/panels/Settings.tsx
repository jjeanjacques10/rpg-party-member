import { useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";

type Values = Record<string, string | number | boolean | string[] | null>;
type Devices = { inputs: { id: string; name: string }[]; outputs: { id: string; name: string }[] };

type Field = [key: string, label: string, options?: [value: string, label: string][]];

// Ajustes tecnicos ficam recolhidos em "Avançado".
const ADVANCED = new Set([
  "wake_min_confidence", "wake_cooldown_s", "followup_window_s", "sample_rate", "preview_model",
  "preview_interval_s", "stt_device", "stt_compute_type", "vad_threshold", "vad_min_silence_ms",
  "denoise", "speaker_threshold", "max_output_tokens", "max_context_chars", "recent_segments",
]);

export function Settings({ run }: { run: Run }) {
  const [values, setValues] = useState<Values | null>(null);
  const [characters, setCharacters] = useState<string[]>([]);
  const [devices, setDevices] = useState<Devices>({ inputs: [], outputs: [] });
  const [wake, setWake] = useState("");
  const [message, setMessage] = useState("");

  useEffect(() => {
    void run(async () => {
      const data = await api<{ settings: Values; characters: string[] }>("/settings");
      setValues(data.settings);
      setCharacters(data.characters);
      setWake((data.settings.wake_words as string[]).join(", "));
      setDevices(await api<Devices>("/devices"));
    });
  }, [run]);

  if (!values) return <p>Carregando…</p>;

  const deviceOptions = (list: Devices["inputs"]): [string, string][] => [
    ["", "padrão do sistema"],
    ...list.map((d): [string, string] => [d.id, d.name]),
  ];

  const taskProviders: [string, string][] = [
    ["", "o mesmo das falas"],
    ["claude-code", "Claude (plano Pro)"],
    ["anthropic", "Claude (chave da API, paga)"],
    ["ollama", "Ollama"],
  ];

  const groups: [string, Field[]][] = [
    ["Personagem e ativação", [
      ["character", "Personagem", characters.map((c): [string, string] => [c, c])],
      ["wake_min_confidence", "Confiança mínima da chamada (0-1)"],
      ["wake_cooldown_s", "Intervalo entre chamadas (s)"],
      ["followup_window_s", "Espera pela pergunta após o nome (s)"],
    ]],
    ["Áudio e transcrição", [
      ["input_device", "Microfone", deviceOptions(devices.inputs)],
      ["output_device", "Saída de áudio", deviceOptions(devices.outputs)],
      ["sample_rate", "Taxa de captura (Hz)"],
      ["stt_model", "Modelo Whisper", ["auto", "small", "medium", "large-v3-turbo"].map((v) => [v, v])],
      ["stt_device", "Processador", ["auto", "cuda", "cpu", "mps"].map((v) => [v, v])],
      ["live_preview", "Mostrar rascunho enquanto a pessoa fala"],
      ["preview_model", "Modelo do rascunho", ["small", "medium", "large-v3-turbo"].map((v) => [v, v])],
      ["preview_interval_s", "Atualizar o rascunho a cada (s)"],
      ["stt_compute_type", "Precisão do cálculo (compute type)", ["auto", "float16", "int8_float16", "int8"].map((v) => [v, v])],
      ["vad_threshold", "Sensibilidade do detector de voz (0-1, menor = mais sensível)"],
      ["vad_min_silence_ms", "Pausa que encerra uma fala (ms)"],
      ["denoise", "Redução de ruído (requer o extra denoise)"],
      ["speaker_threshold", "Exigência para reconhecer uma voz (0-1, maior = mais rígido)"],
    ]],
    ["Raciocínio (LLM)", [
      ["llm_provider", "Provedor", [["", "do .env"], ["claude-code", "Claude (plano Pro)"], ["anthropic", "Claude (chave da API, paga)"], ["ollama", "Ollama"]]],
      ["llm_model", "Modelo (vazio = .env)"],
      ["max_output_tokens", "Máximo de tokens de saída"],
      ["max_context_chars", "Máximo de contexto (caracteres)"],
      ["recent_segments", "Falas recentes no contexto"],
    ]],
    ["Divisão de tarefas", [
      ["summary_provider", "Resumo da sessão", taskProviders],
      ["summary_model", "Modelo do resumo (vazio = .env)"],
      ["import_provider", "Leitura de ficha em texto", taskProviders],
      ["import_model", "Modelo da leitura (vazio = .env)"],
      ["fallback_api", "Se o plano Pro falhar, usar a chave da API (paga)"],
      ["fallback_local", "Se o Claude falhar, responder com o Ollama"],
    ]],
    ["Iniciativa", [
      ["filter_offgame", "Ocultar conversa fora do jogo (o Ollama local classifica)"],
      ["filter_pause_s", "Pausa antes de filtrar (s)"],
      ["dice_enabled", "O personagem rola os próprios dados (5ª edição)"],
      ["raise_hand", "Levantar a mão quando quiser contribuir (sem som)"],
      ["hand_provider", "Quem avalia (o Ollama é local e não gasta o plano)", [["ollama", "Ollama"], ["claude-code", "Claude (plano Pro)"]]],
      ["hand_pause_s", "Pausa na conversa antes de avaliar (s)"],
      ["hand_interval_s", "Intervalo mínimo entre avaliações (s)"],
      ["hand_min_lines", "Falas novas necessárias"],
    ]],
    ["Voz", [
      ["tts_engine", "Motor", [["kokoro", "Kokoro"], ["piper", "Piper"], ["none", "somente texto"]]],
      ["tts_voice", "Voz (vazio = da ficha; pm_alex, pm_santa, pf_dora)"],
      ["tts_speed", "Velocidade (0.5-2)"],
      ["tts_volume", "Volume (0-2)"],
      ["mute_mic_while_speaking", "Ignorar microfone enquanto fala (evita eco)"],
      ["wake_chime", "Bipe quando ouvir o nome"],
    ]],
  ];

  const nullable = new Set(["input_device", "output_device"]);
  const set = (key: string, value: Values[string]) => setValues({ ...values, [key]: value });

  const save = () =>
    run(async () => {
      setMessage("");
      const wake_words = wake.split(",").map((w) => w.trim()).filter(Boolean);
      await api("/settings", "PUT", { ...values, wake_words });
      setMessage("Configurações salvas.");
    });

  const test = () =>
    run(async () => {
      setMessage("Testando…");
      const result = await api<{ message: string }>("/health");
      setMessage(result.message);
    });

  const field = ([key, label, options]: Field) => {
    const value = values[key];
    return (
      <label key={key} className={typeof value === "boolean" && !options ? "check" : undefined}>
        {label}
        {options ? (
          <select value={String(value ?? "")} onChange={(e) => set(key, nullable.has(key) && !e.target.value ? null : e.target.value)}>
            {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
          </select>
        ) : typeof value === "boolean" ? (
          <input type="checkbox" checked={value} onChange={(e) => set(key, e.target.checked)} />
        ) : typeof value === "number" ? (
          <input type="number" step="any" value={value} onChange={(e) => set(key, Number(e.target.value))} />
        ) : (
          <input value={String(value ?? "")} onChange={(e) => set(key, e.target.value)} />
        )}
      </label>
    );
  };

  return (
    <form className="settings" onSubmit={(e) => { e.preventDefault(); void save(); }}>
      {groups.map(([title, fields]) => {
        const advanced = fields.filter(([key]) => ADVANCED.has(key));
        return (
          <fieldset key={title}>
            <legend>{title}</legend>
            {fields.filter(([key]) => !ADVANCED.has(key)).map(field)}
            {title === "Personagem e ativação" && (
              <label>
                Nomes de chamada (vírgula; vazio = da ficha)
                <input value={wake} onChange={(e) => setWake(e.target.value)} />
              </label>
            )}
            {advanced.length > 0 && (
              <details>
                <summary>Avançado</summary>
                {advanced.map(field)}
              </details>
            )}
          </fieldset>
        );
      })}
      <div className="save-bar">
        <button className="primary">Salvar</button>
        <button type="button" onClick={test}>Testar LLM</button>
        <span role="status">{message}</span>
      </div>
    </form>
  );
}
