import assert from "node:assert/strict";
import { test } from "node:test";
import { clock, describe, micOpen } from "../src/status.ts";

const base = {
  status: { mic: "listening", stt: "idle", llm: "idle", tts: "idle", scene: "off", voice: "off", error: "" },
  session: { id: 1 },
  character: "Thorin",
  perceiving: true,
  hand: "",
  llm: { provider: "claude-code", model: "x" },
};
type Changes = Partial<Omit<typeof base, "status">> & { status?: Partial<(typeof base)["status"]> };
const state = (changes: Changes = {}) =>
  ({ ...base, ...changes, status: { ...base.status, ...changes.status } }) as never;
const kind = (changes: Changes = {}, heard = "") => describe(state(changes), true, heard).kind;

test("cada situacao tem um estado proprio", () => {
  assert.equal(kind(), "listening");
  assert.equal(kind({ status: { mic: "paused" } }), "paused");
  assert.equal(kind({ status: { mic: "off" } }), "off");
  assert.equal(kind({ session: null as never }), "nosession");
  assert.equal(kind({ status: { llm: "thinking" } }), "thinking");
  assert.equal(kind({ status: { tts: "speaking" } }), "speaking");
  assert.equal(kind({ status: { llm: "error" } }), "error");
  assert.equal(kind({}, "Thorin?"), "heard");
  assert.equal(kind({ perceiving: false }), "offscene");
});

test("gravacao e fala tem prioridade, e aviso de reserva nao vira falha", () => {
  assert.equal(kind({ perceiving: false, status: { scene: "recording" } }), "recording");
  assert.equal(kind({ perceiving: false, status: { tts: "speaking" } }), "speaking");
  assert.equal(kind({ status: { error: "Claude indisponivel. Usei o modelo local." } }), "listening");
});

test("sem conexao nunca afirma que esta ouvindo", () => {
  assert.equal(describe(state(), false, "").kind, "offline");
});

test("microfone aberto inclui narracao e cadastro de voz", () => {
  assert.equal(micOpen(state({ status: { mic: "off", scene: "recording" } })), true);
  assert.equal(micOpen(state({ status: { mic: "off", voice: "recording" } })), true);
  assert.equal(micOpen(state({ status: { mic: "off" } })), false);
  assert.equal(clock(75), "1:15");
});
