# Arquitetura

Um processo Python (FastAPI) que também serve a interface React compilada.

| Módulo (`src/party_member/`) | Responsabilidade |
|---|---|
| `audio/capture.py` | filas e threads: PortAudio → VAD → Whisper |
| `audio/vad.py` | segmentação com o `VADIterator` do Silero e buffer circular de pré-fala |
| `audio/stt.py` | Faster-Whisper, escolha de dispositivo e fallback para CPU |
| `audio/playback.py`, `audio/devices.py` | saída interrompível e lista de dispositivos |
| `activation.py` | `ActivationDetector`: chamada direta × menção casual |
| `session.py` | `SessionManager`: estados, ativação, resposta, voz, resumo |
| `context.py` | prompt estático (ficha, cacheável) e dinâmico (mesa agora) |
| `memory.py`, `db.py` | SQLModel + FTS5 |
| `llm/` | `LLMProvider` com `ClaudeCodeProvider` (plano), `AnthropicProvider` (API) e `OllamaProvider` |
| `tts/` | `TTSProvider` com Kokoro e Piper |
| `audio/speakers.py` | impressão de voz (sherpa-onnx) e comparação por similaridade |
| `importer.py` | ficha (arquivo) → rascunho do LLM → revisão → pasta do personagem |
| `api.py`, `events.py`, `cli.py` | REST, WebSocket, linha de comando |

## Concorrência

A callback do microfone só enfileira. VAD e Whisper têm uma thread cada, com filas limitadas que
descartam o mais antigo se o processamento atrasar. O texto passa para o loop `asyncio`, onde são
feitos persistência, detecção e a chamada ao LLM (assíncrona). Síntese e reprodução rodam em threads
auxiliares, frase a frase, para começar a tocar antes de sintetizar tudo.

## Narrar a cena

Gravação sob demanda (no microfone já aberto, ou aberto só enquanto grava), transcrita de uma vez
com o filtro de pausas do Faster-Whisper. O texto substitui a "cena atual" da sessão, que vai no
topo do contexto, e não conta como fala da mesa nem ativa o personagem.

## Dados

`dice.py` monta as rolagens a partir da ficha e as lista no prompt. O modelo termina a fala com
`[[rolar: nome]]`; o app remove o marcador, rola e anuncia. O marcador só é lido da saída do modelo,
nunca da transcrição.

## Em cena

`people.py` (NPCs) e `monsters.py` (criaturas) comparam as falas com listas locais, sem LLM, e buscam
uma imagem de uso livre em segundo plano. O grupo vem da ficha e dos participantes. O resultado só vai
para a tela: nunca para o prompt.
Saídas e retornos são lidos por padrões de frase (`people.presence`), com correção manual na tela.

A "história até agora" (tabela `story`, uma por personagem) é a exceção: entra no bloco fixo do
prompt, que é cacheável.


## Regras

`rules.py` é um conjunto de funções puras sobre `State` (vida, condições, recursos, turno), persistido
por personagem em `CharacterState`. O modelo recebe o estado no prompt e pede ações por marcadores
(`[[rolar: ...]]`, `[[usar: ...]]`); o código valida e aplica, e a recusa vira parte da fala. Eventos
ouvidos são interpretados por expressões regulares, sem LLM, e só valem após confirmação.

## Rascunho ao vivo

Sem texto final na fila, a própria thread de transcrição decodifica a fala em andamento com um
modelo menor (`beam_size=1`), então o final sempre tem prioridade e nunca há duas inferências ao
mesmo tempo. O evento `partial` só existe na tela.

## Contexto e economia de tokens

- **Sistema** (igual em todas as chamadas): regras do jogador, ficha, personalidade, história. É
  marcado para prompt caching (TTL de 1 h, pois as chamadas na mesa são espaçadas).
- **Usuário** (muda a cada chamada): estado da aventura, memórias relevantes, falas antigas
  relacionadas, conversa recente e a pergunta. Limitado por "máximo de contexto" (caracteres).
- Chamadas ao LLM: ativação do personagem, resumo no encerramento (se pedido) e importação de ficha
  (uma por arquivo). Nada mais.
  "Testar LLM" não consome tokens.

## Memória e metagaming

Cada memória tem escopo (`session`, `long`, `personal`) e conhecimento:

| `knowledge` | Vai para o LLM? |
|---|---|
| `character` (o personagem sabe) | sim |
| `player` (só o jogador sabe) | não |
| `unknown` (o personagem desconhece) | não |

Na transcrição, o equivalente é `perceived`: falas ditas "fora de cena" são guardadas, mas não
entram no contexto, na busca nem no resumo. A separação depende de a pessoa marcar: o app não tem
como deduzir sozinho o que o personagem presenciou.

Recuperação: busca FTS5 (BM25, sem diferenciar acentos) pelo assunto recente, mais as memórias
recentes da sessão e as de importância 4 ou 5.

## Iniciativa (levantar a mão)

Depois de uma pausa, `initiative.py` pergunta a um modelo (Ollama por padrão) se as falas novas pedem
a participação do personagem. É a única chamada de LLM feita sem o usuário pedir, por isso vem
desligada por padrão e nunca gera fala nem som. A mão abaixa sozinha em 90 s ou quando a mesa muda
de assunto.

## Ativação

O nome é comparado foneticamente (th/t, m/n final, acentos) com similaridade do RapidFuzz. A posição
na frase define a confiança: vocativo no início ou no fim ativa; "o Thorin", "do Thorin" ou o nome
como sujeito de uma narração não. Se só o nome for dito, o app espera a pergunta por alguns
segundos. Há intervalo mínimo entre chamadas e nenhuma nova ativação durante uma resposta.

## Segurança

Sem autenticação, por ser um app local de um usuário. Por isso: bind em `127.0.0.1`, lista de hosts
aceitos (contra DNS rebinding), e recusa de `Origin` externo em escritas e no WebSocket. Qualquer
programa rodando no seu usuário ainda consegue chamar a API; não a exponha na rede.
