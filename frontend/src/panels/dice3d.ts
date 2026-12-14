import type DiceBox from "@3d-dice/dice-box-threejs";
import type { Roll } from "./DiceOverlay";

const PREFERENCE = "dados3d";
const STAGE = "dice-stage";
const LIMIT_MS = 8000; // se o navegador pausar a animacao, o resultado aparece mesmo assim

export const wants3d = () => localStorage.getItem(PREFERENCE) !== "nao";
export const set3d = (on: boolean) => localStorage.setItem(PREFERENCE, on ? "sim" : "nao");

function webgl(): boolean {
  const canvas = document.createElement("canvas");
  return !!(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
}

// A biblioteca troca os valores do d4 (testado: pedia 3, caia em 1); ele usa a animacao 2D.
const RELIABLE = [6, 8, 10, 12, 20];

export function can3d(rolls: Roll[]): boolean {
  const dice = rolls.flatMap((r) => r.dice);
  const reliable = dice.length > 0 && dice.every(([sides]) => RELIABLE.includes(sides));
  return reliable && wants3d() && !window.matchMedia("(prefers-reduced-motion: reduce)").matches && webgl();
}

/** Um conjunto por dado, na ordem, com os valores que o app ja sorteou: "1d20+1d8@14,5". */
export function notation(rolls: Roll[]): string {
  const dice = rolls.flatMap((r) => r.dice);
  return `${dice.map(([sides]) => `1d${sides}`).join("+")}@${dice.map(([, value]) => value).join(",")}`;
}

let box: Promise<DiceBox> | null = null;
let size = "";

async function create(): Promise<DiceBox> {
  const { default: Box } = await import("@3d-dice/dice-box-threejs"); // so carrega quando ha dado
  const stage = document.getElementById(STAGE)!;
  stage.replaceChildren();
  const instance = new Box(`#${STAGE}`, {
    sounds: false,
    shadows: true,
    theme_material: "plastic",
    theme_customColorset: {
      name: "grimorio",
      foreground: "#ffffff",
      background: "#0a5a68",
      outline: "#102a3a",
      texture: "none",
    },
    light_intensity: 0.9,
    baseScale: 90,
    strength: 1.4,
  });
  await instance.initialize();
  return instance;
}

/** Rola em 3D e devolve os valores em que os dados pararam, ou null se nao foi possivel. */
export async function roll3d(rolls: Roll[]): Promise<number[] | null> {
  try {
    const current = `${window.innerWidth}x${window.innerHeight}`;
    if (!box || size !== current) {
      size = current;
      box = create();
    }
    const instance = await box;
    const result = await Promise.race([
      instance.roll(notation(rolls)),
      new Promise<null>((resolve) => window.setTimeout(() => resolve(null), LIMIT_MS)),
    ]);
    const landed = result ? result.sets.flatMap((s) => s.rolls.map((r) => r.value)) : [];
    const expected = rolls.flatMap((r) => r.dice.map(([, value]) => value));
    if (landed.length && landed.join() !== expected.join()) {
      instance.clearDice(); // nunca deixar na tela um numero diferente do sorteado
      console.warn("Dados 3D pararam em outro valor", { expected, landed });
      return null;
    }
    return landed;
  } catch (error) {
    console.warn("Dados 3D indisponíveis, usando a animação simples", error);
    box = null;
    return null;
  }
}

export async function clear3d(): Promise<void> {
  (await box)?.clearDice();
}
