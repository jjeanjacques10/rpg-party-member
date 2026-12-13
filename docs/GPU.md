# GPU e desempenho

## NVIDIA (Windows / Linux) — ainda não testado

O código foi desenvolvido e testado num Mac. O caminho CUDA segue a documentação do
[faster-whisper](https://github.com/SYSTRAN/faster-whisper#gpu), mas **precisa ser verificado na
RTX 4060 Ti**.

1. Instale um driver NVIDIA recente (CUDA 12).
2. `uv sync --extra cuda` (o `setup` já faz isso quando encontra `nvidia-smi`). Isso traz cuBLAS e
   cuDNN 9 como pacotes pip; não é preciso instalar o CUDA Toolkit.
3. Baixe o modelo grande: `uv run --no-sync python scripts/download_models.py --whisper large-v3-turbo`.
4. Meça:

```bash
uv run --no-sync python scripts/benchmark_stt.py
```

Com `auto`, havendo GPU o app usa `large-v3-turbo` em `int8_float16`; se a GPU falhar ao carregar ou
inferir, cai para CPU e registra o erro no log. Para os 8 GB de VRAM, lembre que um modelo do Ollama
na mesma GPU disputa memória: com Claude a placa fica livre para o Whisper.

O Kokoro roda em CPU (é suficiente para frases curtas).

## Apple Silicon

Medido neste projeto num Apple M5, com 11,7 s de fala **sintética** (voz limpa; a mesa real será
pior):

| Modelo | Dispositivo | Tempo | RTF | WER |
|---|---|---|---|---|
| small int8 | CPU | 2,6 s | 0,22 | 0% |
| medium int8 | CPU | 7,1 s | 0,61 | 0% |
| large-v3-turbo int8 | CPU | 21,6 s | 1,85 | 0% |
| small float16 | MPS | 1,1 s | 0,09 | 0% |
| large-v3-turbo float16 | MPS | 5,4 s | 0,46 | 0% |

O CTranslate2 marca o backend `mps` como experimental, por isso `auto` usa CPU. No Mac vale escolher
**Processador = mps** em Configuração; com `mps`, o modelo `auto` é o `large-v3-turbo`
(baixe com `--whisper large-v3-turbo`). Se o servidor fechar sozinho, volte para `cpu`.

Detecção da chamada, medida em 36 frases sintéticas curtas (limpas e com ruído) no M5 com `mps`:

| Modelo | Chamadas detectadas | Tempo por fala |
|---|---|---|
| small | 23/36 | 0,6 s |
| large-v3-turbo | 34/36 | 1,7 s |

O `small` costuma apagar o nome no começo da frase. Passar o nome ao Whisper como `hotwords`
piorou os dois modelos, por isso o app não faz isso.

### Pausa que encerra uma fala

Medido numa gravação real de narração (209 s, `large-v3-turbo`, `mps`). Cada trecho custa cerca de
1,6 s de transcrição, qualquer que seja o tamanho:

| Pausa | Trechos | Transcrição total | Texto |
|---|---|---|---|
| 700 ms | 48 | 79 s | frases partidas, mais erros |
| **1200 ms (padrão)** | 26 | 44 s | bem melhor |
| 2000 ms | 14 | 27 s | o melhor, mas demora mais a reagir |

Narração com pausas dramáticas favorece valores maiores; ajuste em Configuração.
`scripts/transcribe_file.py` processa qualquer gravação pela mesma cadeia (`--silence-ms` para comparar).

Meça com uma gravação real da mesa antes de escolher o modelo:

```bash
uv run --no-sync python scripts/benchmark_stt.py --audio mesa.wav --reference mesa.txt
```
