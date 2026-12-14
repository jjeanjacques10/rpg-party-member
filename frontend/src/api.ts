export type Utterance = {
  id: number;
  speaker: string;
  content: string;
  source: "mic" | "manual" | "character" | "scene" | "dice";
  perceived: boolean;
  off_game: boolean;
  created_at: string;
};

export type Participant = {
  id: number;
  role: "mestre" | "jogador";
  player_name: string;
  character_name: string;
  label: string;
  has_voice: boolean;
  samples: number;
};

export type GameSession = {
  id: number;
  started_at: string;
  ended_at: string | null;
  summary: string;
  situation: string;
  location: string;
  npcs: string;
  pending: string;
};

export type State = {
  status: { mic: string; stt: string; llm: string; tts: string; scene: string; voice: string; story: string; campaign: string; error: string };
  session: GameSession | null;
  character: string;
  perceiving: boolean;
  hand: string;
  show_monsters: boolean;
  llm: { provider: string; model: string };
};

export type Memory = {
  id: number;
  title: string;
  content: string;
  scope: "session" | "long" | "personal";
  category: string;
  knowledge: "character" | "player" | "unknown";
  importance: number;
};

export type Interaction = {
  id: number;
  answer: string;
  question: string;
  trigger: string;
  latency_ms: number;
  cost_usd: number | null;
};

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export async function readResponse<T>(response: Response): Promise<T> {
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = data?.detail;
    throw new ApiError(typeof detail === "string" ? detail : `Erro ${response.status}`, response.status);
  }
  return data as T;
}

export async function api<T = unknown>(path: string, method = "GET", body?: unknown): Promise<T> {
  const response = await fetch(`/api${path}`, {
    method,
    headers: body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  return readResponse<T>(response);
}
