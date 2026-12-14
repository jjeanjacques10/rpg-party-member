# AI RPG Party Member

Um jogador artificial para RPG de mesa presencial: escuta a mesa por um microfone, transcreve
localmente em português, mantém ficha, personalidade e memória, e **só responde quando chamado**.
Ele é um membro da party, não o mestre.

```
microfone → SoundDevice → Silero VAD → Faster-Whisper → transcrição ─┬→ memória (SQLite/FTS5)
                                                                     └→ chamou o personagem?
                                              contexto relevante → Claude ou Ollama → Kokoro → som
```

Escutar não gasta tokens: VAD, transcrição, detecção de chamada e memória rodam no computador.

## Instalação

Precisa de [uv](https://docs.astral.sh/uv/) (ele instala o Python 3.12), Node.js 22+ e cerca de 5 GB
livres. No Linux, instale também o PortAudio (`sudo apt install libportaudio2`).

macOS / Linux:

```bash
scripts/setup.sh
```

Windows (PowerShell):

```powershell
scripts\setup.ps1
```

O script instala as dependências (com as bibliotecas CUDA se houver `nvidia-smi`), baixa o Kokoro e o
Whisper `small`, compila a interface e cria o `.env`. **Com GPU NVIDIA ou Apple Silicon, baixe também o modelo maior:**

```bash
uv run --no-sync python scripts/download_models.py --whisper small large-v3-turbo
```

## Escolha o LLM (arquivo `.env`)

**Claude pelo seu plano Pro ou Max (`LLM_PROVIDER=claude-code`).** Usa a CLI oficial `claude -p`, já
logada com a sua conta (`claude auth login`). O uso sai dos **limites do plano**, os mesmos do Claude e
do Claude Code, sem cobrança por token. O app não repassa a `ANTHROPIC_API_KEY` para a CLI, recusa
login que não seja o do plano e para se a conta entrar em "uso extra" pago. Medido num M5 com Haiku
5.5: cerca de 2 a 4 s por fala. Fotos de ficha também são lidas por este caminho.

**Claude pela API (`LLM_PROVIDER=anthropic`, pago à parte).** A assinatura do Claude ou do Claude Code **não** dá acesso programático à API.
É preciso uma conta no [Claude Console](https://platform.claude.com) com cobrança própria e uma destas
opções: `ant auth login`, ou uma chave em `ANTHROPIC_API_KEY`.

```
LLM_PROVIDER=anthropic
ANTHROPIC_MODEL=claude-haiku-5-5
```

| Modelo | Entrada / saída (US$ por 1M tokens) |
|---|---|
| `claude-opus-5-5` | 4,00 / 20,00 |
| `claude-sonnet-5-5` | 2,00 / 10,00 |
| `claude-haiku-5-5` (padrão) | 0,10 / 0,50 |

Preços de 2026-11-03; confira a tabela oficial. Estimativa (não medida): no Haiku 5.5, uma fala custa
menos de US$ 0,001; no Opus 5.5, da ordem de US$ 0,01 a 0,02. O painel **Consumo** mostra o valor real pelos tokens informados
pela API. Para mudar preços, crie `data/pricing.yaml` no formato de `src/party_member/llm/pricing.yaml`.

Nos modelos que suportam, o app pede `fallbacks="default"`: se o modelo recusar um pedido por filtro
de segurança, a API reprocessa em outro modelo.

### Divisão entre Claude e Qwen

| Tarefa | Padrão | Onde mudar |
|---|---|---|
| Falas do personagem | Claude Haiku 5.5 (neste computador, pelo plano Pro) | `.env` ou Configuração → Raciocínio |
| Leitura de ficha | o mesmo das falas (fotos: sempre Claude) | Configuração → Divisão de tarefas |
| Resumo da sessão | o mesmo das falas; neste computador, Ollama | Configuração → Divisão de tarefas |

Se o Claude falhar, o app tenta as reservas em ordem e avisa na tela: a `ANTHROPIC_API_KEY` (paga,
só a partir do plano Pro e se a opção "usar a chave da API" estiver ligada; desligada por padrão) e
depois o Ollama. O Qwen
roda no computador e não custa nada; o Haiku custa US$ 0,10 / 0,50 por 1M tokens, o que dá menos de
um milésimo de dólar por fala (estimativa).

**Ollama (local, sem internet).**

```
LLM_PROVIDER=ollama
OLLAMA_MODEL=qwen3:14b
```

## Uso

```bash
scripts/run.sh
```

Abra <http://127.0.0.1:8765>. Depois:

1. **Configuração**: escolha microfone e saída de áudio; "Testar LLM".
2. **Iniciar sessão** e **Ligar escuta** (avise a mesa: o app pede a sua confirmação).
3. Conversem normalmente. Para falar com o personagem, diga o nome: *"Thorin, o que você acha?"*
4. **Narrar cena** (tecla `N`): descreva em voz alta o que o personagem vê e aperte de novo. O texto
   vira a visão atual dele (pode corrigir na caixa), sem gastar tokens. Funciona com a escuta
   ligada ou não; `Esc` descarta.
5. Botão **Chamar** ou tecla `C` para ele falar; `Esc` cancela e interrompe (com a aba em foco).
6. **Fora de cena** quando o personagem não presenciar algo (party dividida, segredo, conversa fora
   do jogo). O que for dito assim não entra no contexto dele. Cada linha também pode ser ocultada
   ou corrigida depois.
7. **Encerrar sessão**; marque "gerar resumo" para transformar a sessão em memórias (usa o LLM).

No macOS, o terminal que roda o app precisa de permissão em *Ajustes → Privacidade e Segurança →
Microfone*. Sem ela o áudio chega mudo e nada é transcrito.

### Sem microfone (modo demo)

Na interface, use o campo "Simular uma fala da mesa". No terminal:

```bash
uv run --no-sync party-member demo --provider ollama
```

## Dados do personagem (5ª edição)

Se a ficha tiver um bloco `dnd5e`, o personagem rola os próprios dados. O app faz a conta com os
números da ficha (modificadores, proficiência, vantagem, crítico) usando a biblioteca `d20`; o modelo
só escolhe a ação e pede a rolagem, nunca inventa o número. **Quem decide se deu certo é o mestre.**

- Pela voz: "Thorin, faça um teste de percepção", ou na vez dele em combate.
- Pela tela: painel **Dados** na aba Mesa (sem gastar tokens).

```yaml
dnd5e:
  bonus_proficiencia: 3
  salvaguardas: [força, constituição]
  pericias: [atletismo, percepção]
  especializacao: []          # perícias com bônus dobrado
  ataques:
    - {nome: Machado de batalha, atributo: força, dano: 1d8}  # bonus: 1 para arma mágica
```

Cada rolagem é descrita em voz alta (o que saiu em cada dado e o que foi somado). Na tela, os dados
rolam em 3D, param no número que o app sorteou e um cartão mostra a conta. Desmarque "dados em 3D"
no painel para usar a animação simples, que também é usada no d4, com "reduzir movimento" ligado no
sistema ou sem WebGL.

### Regras que o app aplica

A IA **escolhe** a ação; o código decide se pode, rola e atualiza a ficha (painel **em jogo**).

| Regra | Como |
|---|---|
| Modificadores, proficiência pelo nível, perícias, especialização | calculados da ficha |
| Vantagem e desvantagem juntas se anulam | sempre |
| Ataque: 20 natural acerta e é crítico (dobra os dados), 1 erra | só em ataques |
| Turno: ação, ação bônus, reação e número de ataques (Ataque Extra) | a partir de "é a sua vez", "vez do Thorin" ou **Meu turno**, até **Fim do combate** |
| Retomar Fôlego, Surto de Ação, poção | gastos e recarregados em descanso curto ou longo |
| Vida, temporária, resistência, cair a 0, salvaguardas contra a morte, dano maciço | automático |
| Condições (envenenado, caído, cego, atordoado...) | mudam as rolagens ou impedem agir |
| Dados de vida e descanso longo | pelos botões |

Dano, cura, condições e descansos ditos na mesa com o nome dele ("Thorin, você toma 8 de dano")
aparecem como **Ouvi: ... [Aplicar] [Ignorar]**: nada muda sem a sua confirmação.

**Não são aplicadas:** magias e concentração, exaustão, cobertura, alcance, ataques com vantagem de
quem ataca o personagem, estilos de luta e a CA contra ataques (o mestre decide o acerto).

No `character.yaml`, além do bloco abaixo: `dado_de_vida`, `ataques_por_acao`, `recursos` e
`resistencias` (se faltarem, são deduzidos das habilidades).

Os atributos vêm de `attributes` (força, destreza, ...). Ao importar uma ficha de 5ª edição o bloco é
preenchido; confira no rascunho.

## Ensaio completo

```bash
uv run --no-sync python scripts/functional_test.py
```

Roda uma sessão inteira com os modelos reais, com placa de som virtual e uma cópia das configurações,
sem tocar na sua campanha. Consome algumas chamadas curtas do seu plano.

## Conversa fora do jogo

Com o filtro ligado (Configuração → Iniciativa), o Ollama local separa o que não é da aventura
(comida, telefone, dúvida de regra, ruído). Essas falas somem da transcrição e não entram no contexto,
na busca nem no resumo. **Nada é apagado:** use "mostrar fora do jogo" e o menu ⋯ para corrigir um
engano. Quem chama o personagem nunca é filtrado.

## Em cena

Na aba Mesa, clique em **Mostrar quem está em cena**. Aparecem três grupos:

- **Grupo:** o personagem (com vida e condições), quem foi cadastrado em Participantes e os
  companheiros listados em `party` na ficha.
- **Personagens do mestre:** reconhecidos pelo cargo ("o ferreiro", "prefeito Aldo"), por nomes que
  você já confirmou ou pelos anotados em "NPCs envolvidos". Um nome próprio solto, nunca visto, não é
  reconhecido: adicione pelo nome.
- **Criaturas:** lista de cerca de 50 nomes em português.

As ilustrações vêm do [Wikimedia Commons](https://commons.wikimedia.org), com autor e licença; para
NPCs são retratos genéricos do cargo. Cada cartão tem **Confirmar**, **Corrigir**, **Outra imagem** e
**Remover**. Nada disso usa LLM nem tokens, e não entra no que o personagem sabe. A busca precisa de
internet e envia só o cargo ou o nome da criatura; sem resultado, o cartão fica sem imagem.

**Saída de cena:** frases como "o prefeito vai embora", "os goblins fogem", "matamos o goblin" ou
"Elara fica para trás" movem o personagem para **Saíram de cena**; "Elara volta" traz de novo. A
leitura é conservadora (negações, perguntas e condições não contam), então use os botões quando ela
não perceber: **saiu** / **voltou**, e **×** para tirar alguém do grupo (vale entre sessões, com
**trazer de volta**). Tirar do painel não altera a ficha nem o que o personagem sabe.

Cada personagem tem uma cor própria, usada no painel e no nome dele na transcrição.

## Entrar numa aventura em andamento

Na aba **Campanha**, em **História até agora**:

1. Conte a aventura do seu jeito: clique em **Ditar** (até 5 minutos, transcrito neste computador) ou
   escreva. Diga o que só os jogadores sabem ("o Thorin não sabe que…").
2. **Organizar com IA** escreve a história e separa os acontecimentos e memórias, marcando quem sabe
   cada coisa. Usa o mesmo modelo da leitura de fichas (por padrão, o das falas).
3. Revise, desmarque o que não quiser e salve. Nada é gravado antes disso.

A história salva (até 6000 caracteres) vai junto em toda fala e vale para todas as sessões daquele
personagem. Para a cena do momento, use **Narrar cena**.

## Quando o mestre passa por cima das regras

O que for autorizado na mesa vale na hora, para o personagem não travar: "pode atacar mais um", "tem
uma ação extra", "tá liberado". "Tem duas ações no turno dela" vira regra da mesa, removível na tela.
Se a frase não for entendida, use **Mestre liberou**. Perguntas, negações e falas para outro jogador
não liberam nada, e a morte continua valendo.

Quando o mestre pede um teste ("você tem um teste de constituição de nível 19"), aparece um botão
para o personagem rolar.

## Para ele não se perder

Durante o jogo, o app mantém um resumo ao vivo da sessão (refeito a cada 30 falas, aparece em
**Campanha → Resumo**) e guarda os fatos novos nas memórias. Ao encerrar, a sessão vira um parágrafo
no fim da **História até agora**, sem reescrever o que você escreveu. Revise as memórias: a
transcrição erra, e conversa de bastidor pode entrar. Usa o modelo das falas, nunca a chave paga como
reserva (`live_recap: false` em `data/settings.json` desliga).

## Pausa e SOUL

Ao clicar em **Pausar escuta** (ou encerrar a sessão), o app junta as novidades na campanha em segundo
plano: resumo, memórias, local, pendências e o parágrafo da sessão na história. Usa o
`claude-sonnet-5-5` pelo mesmo provider das falas (`recap_model` em `data/settings.json`).

Também guarda um **histórico por personagem** (grupo, personagens do mestre e criaturas): o que cada
um fez em cada sessão. Fica na aba **Campanha**, pode ser corrigido ou apagado (o que você corrigir a
IA não reescreve), e nas sessões seguintes o personagem do app recebe o último registro de cada um do
grupo.

Um arquivo `soul.md` na pasta do personagem diz quem ele é: valores, jeito de falar e limites. Vai em
toda fala, aparece na aba Personagem como **Alma** e é mantido quando a ficha é reimportada.

## Transcrição ao vivo

Enquanto alguém fala, um rascunho em cinza aparece e se atualiza (modelo `small`, rápido e menos
preciso). Quando a pessoa pausa, o texto final do modelo principal o substitui. O rascunho não é
salvo, não chama o personagem e não vai para o LLM; a narração da cena também mostra um.

Medido no M5 com uma gravação real: primeiro rascunho cerca de 2 s após o começo da fala,
atualização a cada 1,1 s e texto final cerca de 3 s após a pausa. Desligue em Configuração se o
computador ficar lento.

## Quando ele fala

- **Chamado pelo nome**, pelo botão **Chamar** ou tecla `C`.
- **Na vez dele:** "É a vez do Thorin", "Agora é o Thorin", "O Thorin age agora". Frases como "depois é
  a vez do Thorin" não contam.
- **Levantando a mão** (opcional, em Configuração → Iniciativa): numa pausa da conversa, o Qwen local
  avalia se o personagem teria algo relevante a dizer. Se tiver, aparece "✋ quer falar", **sem som**;
  ele só fala se você clicar em **Ouvir**. A avaliação não gasta o plano, leva alguns segundos e
  divide a GPU com a transcrição. Por padrão, no máximo uma a cada 60 s.

## Quem está falando

Na aba **Participantes**, cadastre o mestre e os jogadores (nome e personagem) e peça a cada um que
**grave a voz** por 10 a 15 segundos, sozinho, no mesmo microfone da mesa. A transcrição passa a sair
como `Mestre (João)` ou `Elara (Ana)`, e o personagem sabe quem está à mesa.

É reconhecimento de vozes cadastradas, feito no computador (sherpa-onnx). Cada trecho é dividido por
falante (diarização mais pausas curtas), então uma troca rápida vira duas linhas. Vozes desconhecidas
e falas muito curtas aparecem como `Mesa`; corrija em "quem falou?" e o app aprende. A impressão de
voz é um dado biométrico: fica só em `data/campaign.db`, o áudio não é guardado, e **remover** o
participante a apaga. Peça o consentimento de cada pessoa.

Medido numa mesa **simulada** (7 vozes sintéticas, eco e ruído; `scripts/speaker_test.py`):

| Situação | Acerto |
|---|---|
| Cada um na sua vez / conversa rápida | 100% |
| Falando por cima | 80 a 90% |
| Respostas de uma ou duas palavras | cerca de 40% (o resto sai como `Mesa`, sem nome errado) |
| Voz não cadastrada ficar como `Mesa` | 83% |
| Só o mestre cadastrado | 85% |

Com pessoas reais, espere menos.

## Vozes dos personagens

Na aba **Personagem**, escolha a voz de cada um, ouça uma amostra e troque o personagem em jogo (com a
sessão encerrada). **Remover** tira da lista um personagem que não está em jogo e guarda a pasta em
`data/backups/`; para trazê-lo de volta, mova a pasta para `characters/`. Há uma voz feminina nativa em português (Dora) e duas masculinas do Kokoro, quatro
masculinas do Piper (se instalado) e vozes femininas de outros idiomas, que leem português com sotaque.

## O personagem

Tudo em `characters/<nome>/`, sem tocar em código:

| Arquivo | Conteúdo |
|---|---|
| `character.yaml` | nome, apelidos (`wake_words`), voz, regras do sistema e quaisquer campos de ficha |
| `personality.md`, `background.md` | personalidade e história |
| `inventory.yaml`, `abilities.yaml` | o que ele tem e sabe fazer |
| `memories/*.yaml` | lembranças iniciais, importadas uma vez |
| `portrait.png` | retrato opcional |

`thorin` é o personagem de demonstração.

### Importar uma ficha

Na aba **Personagem**, escolha o arquivo e clique em **Ler ficha**. O LLM organiza o conteúdo, você
revisa cada arquivo e só então clica em **Salvar e usar**.

| Formato | Quem lê |
|---|---|
| texto, `.md`, `.yaml`, `.json`, `.csv`, `.docx`, `.xlsx`, PDF com texto ou formulário | o provider configurado |
| foto (inclusive HEIC) e PDF escaneado | sempre o Claude, mesmo com Ollama selecionado (precisa da chave) |

Os modelos locais testados não deram conta de imagens. A leitura gasta uma chamada por ficha e
aparece no painel Consumo. Confira os números no rascunho. Substituir um personagem guarda a versão
anterior em `data/backups/` e troca as lembranças iniciais.

## Privacidade

- O servidor escuta só em `127.0.0.1` e recusa pedidos vindos de outros sites.
- O áudio fica na memória e não é gravado nem enviado a ninguém.
- Ao chamar o personagem com Claude, vão para a API a ficha, memórias relevantes e trechos da
  transcrição (inclusive falas das pessoas na mesa). Com Ollama nada sai do computador.
- Cada sessão pode ser apagada por inteiro em **Campanha**. Os dados ficam em `data/campaign.db`.
- A chave da API só existe no `.env`, lido pelo backend.

## Desenvolvimento

```bash
uv run pytest
```

```bash
uv run ruff check src tests scripts
```

```bash
uv run pyright
```

```bash
npm --prefix frontend test
```

Testes que usam os modelos reais são pulados se eles não tiverem sido baixados. Um `uv sync` sem
`--extra ...` desinstala os extras (`cuda`, `piper`, `denoise`). Para mexer na interface, rode o
backend e, em `frontend/`, `npm run dev`.

## Limitações conhecidas

- O reconhecimento de voz só identifica quem se cadastrou e erra mais em falas curtas ou
  sobrepostas.
- Enquanto o personagem fala, o microfone é ignorado para ele não ouvir a própria voz; o que a mesa
  disser nesses segundos se perde. Com headset ou cancelamento de eco, desligue em Configuração.
- A detecção de chamada usa regras de texto. Erra em frases ambíguas; há o botão como alternativa.
- Atalhos funcionam com a aba do navegador em foco, não globalmente.
- A evolução de personalidade é registrada como memória; a ficha não é alterada sozinha.

Mais: [arquitetura](docs/ARCHITECTURE.md) · [decisões técnicas](docs/TECHNOLOGY_DECISIONS.md) ·
[modelos](docs/MODELS.md) · [GPU](docs/GPU.md)
