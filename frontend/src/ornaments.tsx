// Ornamentos desenhados para este app. Todos sao decorativos: o texto ao lado diz o mesmo.
import type { ReactNode } from "react";
import type { Kind } from "./status";

const Svg = ({ children, className = "icon" }: { children: ReactNode; className?: string }) => (
  <svg className={className} viewBox="0 0 24 24" aria-hidden="true" focusable="false">
    {children}
  </svg>
);

const SYMBOLS: Record<Kind, ReactNode> = {
  // ondas chegando: ouvindo
  listening: (
    <>
      <circle cx="7" cy="12" r="2.6" className="solid" />
      <path d="M11.5 7.5a6.5 6.5 0 0 1 0 9M15 4.5a11 11 0 0 1 0 15" />
    </>
  ),
  // balao de fala
  speaking: (
    <>
      <path d="M4 5h16v11h-8l-5 4v-4H4z" />
      <path d="M8 9h8M8 12h5" />
    </>
  ),
  // dado de vinte faces, rolando enquanto pensa
  thinking: (
    <>
      <path d="M12 2.5 20.5 7v10L12 21.500 3.500 17V7z" />
      <path d="M12 7.500 17 15.500H7zM12 2.500v5M20.500 7 17 15.500M3.500 7 7 15.500M3.500 17 7 15.500M20.500 17 17 15.500M12 21.500 7 15.500M12 21.500l5-6" />
    </>
  ),
  // ampulheta
  working: <path d="M6 3h12M6 21h12M8 3c0 5 3 6.500 4 9-1 2.500-4 4-4 9M16 3c0 5-3 6.500-4 9 1 2.500 4 4 4 9" />,
  heard: (
    <>
      <path d="M12 4v10" />
      <circle cx="12" cy="19" r="1.800" className="solid" />
    </>
  ),
  recording: <circle cx="12" cy="12" r="7" className="solid" />,
  paused: <path d="M9 5.500v13M15 5.500v13" />,
  off: (
    <>
      <rect x="9" y="3" width="6" height="11" rx="3" />
      <path d="M5.500 11a6.500 6.500 0 0 0 13 0M12 17.500V21M4 4l16 16" />
    </>
  ),
  // olho fechado por um traco: o personagem nao presencia
  offscene: (
    <>
      <path d="M3 12c2.500-4 5.500-6 9-6s6.500 2 9 6c-2.500 4-5.500 6-9 6s-6.500-2-9-6z" />
      <circle cx="12" cy="12" r="2.500" />
      <path d="M4 4l16 16" />
    </>
  ),
  // livro fechado: sem sessao
  nosession: <path d="M6 3h12v15H7.500A1.500 1.500 0 0 0 6 19.500zM6 19.500A1.500 1.500 0 0 0 7.500 21H18v-3M9.500 7.500h5" />,
  error: (
    <>
      <path d="M12 3.500 21.500 20h-19z" />
      <path d="M12 9.500v5M12 17.500v.100" />
    </>
  ),
  offline: <path d="M9 15l-2 2a3 3 0 0 1-4-4l3-3a3 3 0 0 1 4 0M15 9l2-2a3 3 0 0 1 4 4l-3 3a3 3 0 0 1-4 0M9 3v3M3 9h3M15 21v-3M21 15h-3" />,
};

// Borda irregular de um lacre de cera.
const WAX = (() => {
  const points = Array.from({ length: 120 }, (_, i) => {
    const a = (i / 120) * Math.PI * 2;
    const r = 30 + 1.7 * Math.sin(a * 11) + 0.9 * Math.sin(a * 4 + 1);
    return `${(32 + r * Math.cos(a)).toFixed(2)} ${(32 + r * Math.sin(a)).toFixed(2)}`;
  });
  return `M${points.join("L")}Z`;
})();

/** Lacre de cera com o simbolo do estado atual. */
export function Seal({ kind }: { kind: Kind }) {
  return (
    <span className="seal" aria-hidden="true">
      <svg viewBox="-1 -1 66 66" className="seal-wax" focusable="false">
        <path d={WAX} />
        <circle cx="32" cy="32" r="22" />
      </svg>
      <Svg className="seal-symbol">{SYMBOLS[kind]}</Svg>
    </span>
  );
}

/** Brasao com a inicial do nome. */
export function Crest({ name }: { name: string }) {
  return (
    <svg className="crest" viewBox="0 0 48 56" aria-hidden="true" focusable="false">
      <path className="crest-field" d="M3 3h42v27c0 12-9 19-21 23C12 49 3 42 3 30z" />
      <path className="crest-rim" d="M7.500 7.500h33V30c0 9-6.500 14.500-16.500 18.500C14 44.500 7.500 39 7.500 30z" />
      <text x="24" y="36" textAnchor="middle">{name.trim().charAt(0).toUpperCase()}</text>
    </svg>
  );
}

export const Bubble = () => <Svg>{SYMBOLS.speaking}</Svg>;
export const Quill = () => <Svg><path d="M20 3C12 4 7 9 6 18c6 0 8-2 9-5h-3l5-2c2-2 3-5 3-8zM4 21 13 9" /></Svg>;
export const Heart = () => <Svg><path d="M12 20C6 16 3 12.500 3 8.800A4.600 4.600 0 0 1 12 7a4.600 4.600 0 0 1 9 1.800C21 12.500 18 16 12 20z" /></Svg>;
export const Shield = () => <Svg><path d="M12 3l8 3v6c0 4.500-3 7.500-8 9-5-1.500-8-4.500-8-9V6z" /></Svg>;
