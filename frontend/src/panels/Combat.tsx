import type { Run } from "../App";
import { Dice } from "./Dice";
import { Play, type PlayView } from "./Play";

type Props = { run: Run; view: PlayView | null; character: string; sessionId: number | null };

/** Um cartao so para o combate: vida, turno, rolagens, recursos e condicoes. */
export function Combat({ run, view, character, sessionId }: Props) {
  if (!view) return null;
  return (
    <section className="combat" aria-labelledby="combat-title">
      <h2 id="combat-title">{character} em combate</h2>
      <Play run={run} view={view} character={character} inSession={sessionId !== null}>
        <Dice run={run} sessionId={sessionId} character={character} />
      </Play>
    </section>
  );
}
