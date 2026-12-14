import { useCallback, useEffect, useState } from "react";
import { api } from "../api";
import type { Run } from "../App";
import { Crest, Heart, Shield } from "../ornaments";
import { isScalar, label, splitSheet, text, vital } from "../sheet";
import { Cast } from "./Cast";
import { ImportSheet } from "./ImportSheet";

type Sheet = {
  name: string;
  sheet: Record<string, unknown>;
  soul: string;
  personality: string;
  background: string;
  rules: string;
  wake_words: string[];
  has_portrait: boolean;
};

/** Mostra qualquer estrutura da ficha, sem assumir um sistema de RPG. */
function Value({ value }: { value: unknown }) {
  if (Array.isArray(value)) {
    return <ul className="items">{value.map((v, i) => <li key={i}><Value value={v} /></li>)}</ul>;
  }
  if (value && typeof value === "object") {
    return (
      <dl className="entries">
        {Object.entries(value).map(([k, v]) => (
          <div key={k}>
            <dt>{label(k)}</dt>
            <dd><Value value={v} /></dd>
          </div>
        ))}
      </dl>
    );
  }
  return <>{text(value)}</>;
}

/** Caixa de um numero; vida e defesa ganham um desenho e mais destaque. */
function Stat({ name, value }: { name: string; value: unknown }) {
  const kind = vital(name);
  const shown = text(value);
  return (
    <div className={kind ? `stat vital ${kind}` : "stat"}>
      <dt>
        {kind === "life" && <Heart />}
        {kind === "defense" && <Shield />}
        {label(name)}
      </dt>
      <dd className={shown.length > 5 ? "long" : undefined}>{shown}</dd>
    </div>
  );
}

/** Texto livre em Markdown simples: junta quebras de linha e reconhece listas e titulos. */
function Prose({ source }: { source: string }) {
  return (
    <div className="prose">
      {source.split(/\n\s*\n/).map((block, i) => {
        const parts: { list: boolean; text: string }[] = [];
        for (const line of block.split("\n")) {
          const item = /^\s*[-*]\s+(.*)$/.exec(line);
          const last = parts.at(-1);
          if (item) parts.push({ list: true, text: item[1] });
          else if (/^#+\s/.test(line)) parts.push({ list: false, text: line });
          else if (last && !/^#+\s/.test(last.text)) last.text += ` ${line.trim()}`;
          else parts.push({ list: false, text: line.trim() });
        }
        const items = parts.filter((p) => p.list);
        return (
          <div key={i}>
            {parts.filter((p) => !p.list).map((p, j) =>
              p.text.startsWith("#") ? <h3 key={j}>{p.text.replace(/^#+\s*/, "")}</h3> : <p key={j}>{p.text}</p>,
            )}
            {items.length > 0 && <ul className="items">{items.map((p, j) => <li key={j}>{p.text}</li>)}</ul>}
          </div>
        );
      })}
    </div>
  );
}

export function Character({ run, name, provider }: { run: Run; name: string; provider: string }) {
  const [data, setData] = useState<Sheet | null>(null);
  const load = useCallback(() => void api<Sheet>("/character").then(setData), []);
  useEffect(() => load(), [load, name]); // recarrega quando o personagem muda
  if (!data) return <p>Carregando…</p>;

  const { identity, stats, sections } = splitSheet(data.sheet);
  return (
    <div className="sheet">
      <Cast run={run} active={name} />
      <section className="sheet-head" aria-label={`Ficha de ${data.name}`}>
        <div className="sheet-title">
          {data.has_portrait ? (
            <img className="portrait" src="/api/character/portrait" alt={data.name} />
          ) : (
            <Crest name={data.name} />
          )}
          <h2>{data.name}</h2>
          {identity.length > 0 && (
            <dl className="identity">
              {identity.map(([k, v]) => (
                <div key={k} className={vital(k) ? "vital" : undefined}>
                  <dt>{label(k)}</dt>
                  <dd>{text(v)}</dd>
                </div>
              ))}
            </dl>
          )}
        </div>
        {stats.map(([group, entries]) => (
          <div key={group} className="stat-group">
            <h3>{label(group)}</h3>
            <dl className={Object.keys(entries).some(vital) ? "stats featured" : "stats"}>
              {Object.entries(entries).map(([k, v]) => <Stat key={k} name={k} value={v} />)}
            </dl>
          </div>
        ))}
      </section>

      <div className="sheet-body">
        {data.soul && (
          <section>
            <h2>Alma</h2>
            <Prose source={data.soul} />
          </section>
        )}
        {sections.map(([key, value]) => (
          <section key={key}>
            <h2>{label(key)}</h2>
            {isScalar(value) ? <Prose source={text(value)} /> : <Value value={value} />}
          </section>
        ))}
        {data.personality && (
          <section>
            <h2>Personalidade</h2>
            <Prose source={data.personality} />
          </section>
        )}
        {data.background && (
          <section>
            <h2>História</h2>
            <Prose source={data.background} />
          </section>
        )}
        {data.rules && (
          <section>
            <h2>Regras da mesa</h2>
            <Prose source={data.rules} />
          </section>
        )}
      </div>

      <p className="hint sheet-note">
        Atende por: {data.wake_words.join(", ")}. Edite os arquivos em <code>characters/</code>; as
        mudanças valem na próxima resposta.
      </p>

      <ImportSheet run={run} provider={provider} onSaved={load} />
    </div>
  );
}
