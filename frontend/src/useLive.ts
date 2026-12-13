import { useCallback, useEffect, useState } from "react";
import { api, type State, type Utterance } from "./api";
import type { Roll } from "./panels/DiceOverlay";
import type { Sighting } from "./panels/InScene";
import type { PlayView } from "./panels/Play";

/** Estado e transcricao em tempo real via WebSocket, com reconexao. */
export function useLive() {
  const [state, setState] = useState<State | null>(null);
  const [utterances, setUtterances] = useState<Utterance[]>([]);
  const [connected, setConnected] = useState(false);
  const [monsters, setMonsters] = useState<Sighting[]>([]);
  const [play, setPlay] = useState<PlayView | null>(null);
  const [rolls, setRolls] = useState<{ id: number; rolls: Roll[] } | null>(null);
  const [version, setVersion] = useState(0); // muda a cada resposta, para recarregar listas
  const [heard, setHeard] = useState(""); // fala que acabou de chamar o personagem
  const [draft, setDraft] = useState({ speech: "", scene: "", story: "" }); // rascunho do que esta sendo dito
  const [told, setTold] = useState(""); // relato da aventura (ditado ou digitado), ainda nao organizado

  const sessionId = state?.session?.id ?? null;

  const reload = useCallback(async () => {
    setUtterances(await api<Utterance[]>("/utterances"));
    setMonsters(await api<Sighting[]>("/monsters"));
    setPlay(await api<PlayView | null>("/play"));
  }, []);

  useEffect(() => {
    let socket: WebSocket;
    let timer: number | undefined;
    let closed = false;
    const connect = () => {
      const scheme = location.protocol === "https:" ? "wss" : "ws";
      socket = new WebSocket(`${scheme}://${location.host}/ws`);
      socket.onopen = () => {
        setConnected(true);
        void reload();
      };
      socket.onmessage = (message) => {
        const event = JSON.parse(message.data);
        if (event.type === "state") setState(event.data);
        if (event.type === "utterance") setUtterances((list) => [...list.slice(-199), event.data]);
        if (event.type === "partial") setDraft((d) => ({ ...d, [event.data.kind]: event.data.text }));
        if (event.type === "dictation") setTold((t) => (t ? `${t} ${event.data.text}` : event.data.text));
        if (event.type === "activation") setHeard(event.data.text);
        if (event.type === "dice") setRolls({ id: Date.now(), rolls: event.data });
        if (event.type === "monsters") setMonsters(event.data);
        if (event.type === "play") setPlay(event.data);
        if (event.type === "utterance_update") {
          setUtterances((list) => list.map((u) => (u.id === event.data.id ? event.data : u)));
        }
        if (event.type === "answer") {
          setHeard("");
          setVersion((v) => v + 1);
        }
      };
      socket.onclose = () => {
        setConnected(false);
        setDraft({ speech: "", scene: "", story: "" });
        if (!closed) timer = window.setTimeout(connect, 1500);
      };
    };
    connect();
    return () => {
      closed = true;
      window.clearTimeout(timer);
      socket.close();
    };
  }, [reload]);

  useEffect(() => {
    void reload();
  }, [sessionId, state?.character, reload]);

  useEffect(() => {
    if (!heard) return;
    const timer = window.setTimeout(() => setHeard(""), 12000);
    return () => window.clearTimeout(timer);
  }, [heard]);

  return { state, utterances, connected, version, heard, draft, told, setTold, rolls, monsters, play, reload };
}
