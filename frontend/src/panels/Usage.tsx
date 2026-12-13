import { useEffect, useState } from "react";
import { api } from "../api";

type Totals = Record<string, number>;

export function Usage({ version }: { version: number }) {
  const [data, setData] = useState<Totals | null>(null);
  useEffect(() => {
    void api<Totals>("/usage").then(setData);
  }, [version]);
  if (!data) return <p>Carregando…</p>;
  const items: [string, string][] = [
    ["Interações", String(data.interactions)],
    ["Tokens de entrada", data.input_tokens.toLocaleString("pt-BR")],
    ["… lidos do cache", data.cache_read_tokens.toLocaleString("pt-BR")],
    ["Tokens de saída", data.output_tokens.toLocaleString("pt-BR")],
    ["Custo estimado", `US$ ${data.cost_usd.toFixed(4)}`],
    ["Tempo médio de resposta", `${(data.avg_latency_ms / 1000).toFixed(1)} s`],
    ["Segmentos transcritos", String(data.segments)],
  ];
  return (
    <section>
      <h2>Consumo acumulado</h2>
      <dl className="tiles">
        {items.map(([label, value]) => (
          <div key={label}><dt>{label}</dt><dd>{value}</dd></div>
        ))}
      </dl>
      {data.unpriced_calls > 0 && (
        <p className="error">{data.unpriced_calls} chamada(s) sem preço configurado (veja data/pricing.yaml).</p>
      )}
    </section>
  );
}
