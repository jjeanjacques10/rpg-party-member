<div align="center">

# AI RPG Party Member

**Um jogador artificial para RPG de mesa presencial.**<br>
Ele ouve a mesa, lembra da campanha, rola os próprios dados e só fala quando é chamado.

[![CI](https://github.com/jjeanjacques10/rpg-party-member/actions/workflows/ci.yml/badge.svg)](https://github.com/jjeanjacques10/rpg-party-member/actions/workflows/ci.yml)
![Python 3.12](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-backend-009688?logo=fastapi&logoColor=white)
![React 19](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![Transcrição local](https://img.shields.io/badge/transcri%C3%A7%C3%A3o-local-12703f)
![Idioma](https://img.shields.io/badge/idioma-pt--BR-f2c15b)

[Instalação](#instalação) · [Uso](#uso) · [Guia completo](docs/GUIA.md) · [Privacidade](#privacidade) · [Contribuindo](#contribuindo)

<img src="docs/screenshots/mesa-claro.png" alt="Aba Mesa: faixa do microfone, última fala do personagem, combate, quem está em cena e a transcrição à direita" width="900">

</div>

Ele é um **membro da party**, não o mestre nem um assistente. Senta à mesa com a própria ficha,
personalidade e memória, discorda quando faz sentido e deixa o mestre decidir o que acontece.

## Funcionalidades

- **Escuta sem gastar tokens.** Detecção de voz, transcrição em português e chamada pelo nome rodam no computador.
- **Personagem consistente.** Ficha, alma (`soul.md`), memórias e história da campanha vão junto em cada fala.
- **Regras de D&D 5e no código.** Dados em 3D, turno, ações, vida e condições; o modelo escolhe a ação, nunca o número.
- **Memória de campanha.** Resumo ao vivo, consolidação ao pausar e um histórico por personagem.
- **Sabe quem está falando.** Reconhece as vozes cadastradas, sem enviar áudio para fora.
- **Em cena.** Grupo, personagens do mestre e criaturas citadas, com cor própria para cada um.
- **Você escolhe o modelo.** Claude pelo plano Pro/Max, pela API, ou Ollama totalmente local.

## Telas

<table>
  <tr>
    <td colspan="2">
      <img src="docs/screenshots/mesa-escuro.png" alt="Aba Mesa no tema escuro, com o cartão de uma rolagem de dado">
      <p align="center"><b>Mesa no tema escuro</b>, com a rolagem aberta em um cartão</p>
    </td>
  </tr>
  <tr>
    <td width="50%">
      <img src="docs/screenshots/personagem.png" alt="Aba Personagem: voz, atributos, combate, alma e habilidades">
      <p align="center"><b>Personagem</b>: ficha, voz e alma</p>
    </td>
    <td width="50%">
      <img src="docs/screenshots/campanha.png" alt="Aba Campanha: história até agora, estado da aventura e memórias">
      <p align="center"><b>Campanha</b>: história e memórias</p>
    </td>
  </tr>
</table>

<sub>As capturas usam uma mesa fictícia com o personagem de exemplo, Thorin.</sub>

## Como funciona

```mermaid
flowchart LR
    mic([Microfone]) --> vad[Silero VAD] --> stt[Faster-Whisper] --> log[(Transcrição e memória<br>SQLite + FTS5)]
    stt --> chamou{"Chamou o<br>personagem?"}
    chamou -- não --> log
    chamou -- sim --> ctx[Contexto relevante] --> llm[Claude ou Ollama] --> tts[Kokoro] --> spk([Som])
    log --> ctx
```

## Instalação

### Pré-requisitos

- [uv](https://docs.astral.sh/uv/), que instala o Python 3.12
- Node.js 22 ou mais novo
- Cerca de 5 GB livres
- No Linux, PortAudio (`sudo apt install libportaudio2`)

O desenvolvimento é feito em um Mac com Apple Silicon. Os scripts para Linux e Windows existem, mas
são menos exercitados.

### Passo a passo

```bash
git clone https://github.com/jjeanjacques10/rpg-party-member.git
cd rpg-party-member
scripts/setup.sh          # Windows (PowerShell): scripts\setup.ps1
```

O script instala as dependências, baixa o Kokoro e o Whisper `small`, compila a interface e cria o
`.env`. Com GPU NVIDIA ou Apple Silicon, baixe também o modelo maior:

```bash
uv run --no-sync python scripts/download_models.py --whisper small large-v3-turbo
```

### Escolha o modelo

Edite o `.env`:

| `LLM_PROVIDER` | O que usa | Custo |
|---|---|---|
| `claude-code` | CLI oficial `claude -p`, com a sua conta (`claude auth login`) | limites do plano Pro ou Max |
| `anthropic` | API da Anthropic (`ANTHROPIC_API_KEY` ou `ant auth login`) | por token, à parte da assinatura |
| `ollama` | modelo local, como `qwen3:14b` | nenhum |

Modelos, preços e reservas em caso de falha estão no [guia](docs/GUIA.md#escolha-o-llm-arquivo-env).

## Uso

```bash
scripts/run.sh
```

Abra <http://127.0.0.1:8765> e:

1. Em **Configuração**, escolha microfone e saída de áudio e clique em "Testar LLM".
2. Clique em **Iniciar sessão** e em **Ligar escuta**, depois de avisar a mesa.
3. Conversem normalmente. Para falar com o personagem, diga o nome: *"Thorin, o que você acha?"*

| Atalho | Ação |
|---|---|
| `C` | Chamar o personagem |
| `N` | Narrar a cena por voz |
| `Esc` | Cancelar e interromper |

Sem microfone, use o campo "Simular uma fala da mesa" ou rode
`uv run --no-sync party-member demo --provider ollama`.

Para criar o seu personagem, importe a ficha na aba **Personagem** (texto, Word, Excel, PDF ou foto) ou
edite os arquivos de `characters/<nome>/`. Veja [O personagem](docs/GUIA.md#o-personagem).

## Privacidade

- O servidor escuta só em `127.0.0.1` e recusa pedidos vindos de outros sites.
- O áudio fica na memória e não é gravado nem enviado a ninguém.
- Ao chamar o personagem com Claude, vão para a API a ficha, memórias relevantes e trechos da
  transcrição, **inclusive falas das pessoas na mesa**. Com Ollama nada sai do computador.
- A impressão de voz é um dado biométrico: fica só em `data/campaign.db`. Peça o consentimento de cada pessoa.
- Cada sessão pode ser apagada por inteiro na aba **Campanha**.
- A chave da API só existe no `.env`, lido pelo backend.

## Documentação

| Documento | Conteúdo |
|---|---|
| [Guia de uso](docs/GUIA.md) | Cada recurso em detalhe e as limitações conhecidas |
| [Arquitetura](docs/ARCHITECTURE.md) | Como as peças se encaixam |
| [Decisões técnicas](docs/TECHNOLOGY_DECISIONS.md) | Bibliotecas escolhidas e suas licenças |
| [Modelos](docs/MODELS.md) | Modelos de voz e transcrição |
| [GPU](docs/GPU.md) | Aceleração por placa de vídeo |

## Contribuindo

Contribuições são bem-vindas.

1. Abra uma issue descrevendo o problema ou a ideia.
2. Crie um branch a partir de `main`.
3. Rode as verificações antes de abrir o pull request:

```bash
uv run --no-sync pytest
```

```bash
uv run --no-sync ruff check src tests scripts
```

```bash
uv run --no-sync pyright
```

```bash
npm --prefix frontend test
```

O GitHub Actions roda essas mesmas verificações (e o build da interface) em cada pull request; ele precisa
ficar verde para o merge.

Para mexer na interface, deixe o backend rodando e use `npm run dev` em `frontend/`. Testes que usam os
modelos reais são pulados se eles não tiverem sido baixados. Um `uv sync` sem `--extra ...` desinstala
os extras (`cuda`, `piper`, `denoise`). O ensaio completo, `scripts/functional_test.py`, roda uma sessão
com os modelos reais e consome algumas chamadas do seu plano.

Não envie fichas, gravações, `data/` nem `.env` em issues ou commits.

## Licença

Ainda não definida. Enquanto não houver um arquivo `LICENSE`, todos os direitos são reservados.
Os componentes de terceiros têm licenças próprias, listadas em
[decisões técnicas](docs/TECHNOLOGY_DECISIONS.md).

## Agradecimentos

[Faster-Whisper](https://github.com/SYSTRAN/faster-whisper) ·
[Silero VAD](https://github.com/snakers4/silero-vad) ·
[Kokoro](https://huggingface.co/hexgrad/Kokoro-82M) ·
[sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx) ·
[d20](https://github.com/avrae/d20) ·
[dice-box](https://github.com/3d-dice/dice-box-threejs) ·
[Wikimedia Commons](https://commons.wikimedia.org)
