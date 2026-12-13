"""`party-member serve` (interface web) e `party-member demo` (terminal, sem microfone)."""

from __future__ import annotations

import argparse
import asyncio
import logging

from .config import EnvSettings, load_runtime
from .db import open_database
from .events import EventBus
from .memory import CampaignStore
from .session import SessionManager

HELP = """\
Digite o que a mesa diz. O personagem só responde se for chamado pelo nome.
  /chamar            pede para ele falar agora
  /fora  /volta      o personagem deixa de presenciar / volta a presenciar a cena
  /contexto          mostra o prompt que seria enviado ao LLM
  /sair              encerra (a sessão continua aberta para a próxima vez)
"""


def serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .api import create_app

    env = EnvSettings()
    host, port = args.host or env.app_host, args.port or env.app_port
    print(f"Abra http://{host}:{port}")
    uvicorn.run(create_app(env), host=host, port=port, log_level="info")


async def demo(args: argparse.Namespace) -> None:
    env = EnvSettings()
    runtime = load_runtime(env.data_dir)
    if args.provider:
        runtime.llm_provider = args.provider
    if args.model:
        runtime.llm_model = args.model
    if not args.voice:
        runtime.tts_engine = "none"
    store = CampaignStore(open_database(env.data_dir / "campaign.db"))
    manager = SessionManager(env, runtime, store, EventBus())
    await manager.start_session()
    name = manager.character.name
    info = manager.provider.get_provider_info()
    print(f"Demo com {name} ({info['provider']}: {info['model']})\n{HELP}")

    last_answer = 0
    while True:
        try:
            line = (await asyncio.to_thread(input, "mesa> ")).strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not line:
            continue
        if line == "/sair":
            break
        if line in ("/fora", "/volta"):
            manager.perceiving = line == "/volta"
            continue
        if line == "/contexto":
            print(*manager.build_prompt("manual", ""), sep="\n\n-----\n\n")
            continue
        if line == "/chamar":
            manager.activate()
        else:
            await manager.hear(line, source="manual")
        await manager.wait_idle()
        for item in store.list_interactions(manager.session_id, 1):
            if item.id and item.id > last_answer and item.answer:
                last_answer = item.id
                print(f"{name}> {item.answer}   [{item.latency_ms} ms]")
        if manager.status["error"]:
            print(f"erro: {manager.status['error']}")
            manager.status["error"] = ""


def main() -> None:
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s"
    )
    # Os clientes HTTP logam URLs; nao precisamos disso e evitamos qualquer dado sensivel.
    for noisy in ("httpx", "httpx2"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(prog="party-member")
    sub = parser.add_subparsers(dest="command")
    server = sub.add_parser("serve", help="interface web (padrao)")
    server.add_argument("--host")
    server.add_argument("--port", type=int)
    terminal = sub.add_parser("demo", help="conversa pelo terminal, sem microfone")
    terminal.add_argument("--provider", choices=["claude-code", "anthropic", "ollama"])
    terminal.add_argument("--model")
    terminal.add_argument("--voice", action="store_true", help="tambem falar em voz alta")
    args = parser.parse_args()
    if args.command == "demo":
        asyncio.run(demo(args))
    else:
        if args.command is None:
            args.host = args.port = None
        serve(args)
