// A biblioteca nao traz tipos; declaramos apenas o que usamos.
declare module "@3d-dice/dice-box-threejs" {
  export default class DiceBox {
    constructor(selector: string, options?: Record<string, unknown>);
    initialize(): Promise<void>;
    roll(notation: string): Promise<{ sets: { rolls: { value: number }[] }[] }>;
    clearDice(): void;
    renderer?: { domElement: HTMLCanvasElement; dispose(): void };
  }
}
