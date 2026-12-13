# Decisões técnicas

Versões exatas em `uv.lock` e `frontend/package-lock.json`. Licenças lidas dos metadados dos pacotes
instalados e das páginas dos modelos em 2026-12-13.

## Código

| Ferramenta | Responsabilidade | Alternativas | Justificativa | Licença |
|---|---|---|---|---|
| python-sounddevice | captura e reprodução | PyAudio | mantido, wheels com PortAudio, callbacks | MIT |
| python-soundfile | WAV (benchmark, amostras) | `wave` | formatos e float32 | BSD-3 |
| soxr | reamostragem quando o microfone não abre em 16 kHz | scipy | pequeno e de boa qualidade | LGPL-2.1+ |
| silero-vad | detecção de fala | webrtcvad, cópia embutida no faster-whisper | pacote oficial com `VADIterator` para streaming, modelo ONNX | MIT |
| Wikimedia Commons (API) | imagens de monstros | Openverse, dnd5eapi | livres, com autor e licença por imagem, sem chave | cada imagem tem a sua (CC0, domínio público, CC BY) |
| @3d-dice/dice-box-threejs 0.0.12 (three.js, cannon-es) | dados em 3D | @3d-dice/dice-box, Dice So Nice | única que aceita o resultado de antemão; sem rede. **Sem atualizações desde 2022** e erra o d4 (por isso o d4 fica em 2D) | MIT |
| `rules.py` próprio (SRD 5.1, CC BY 4.0) | regras da 5ª edição | bases de dados SRD (sem motor de regras) | não há motor maduro em Python para a ficha de um jogador | CC BY 4.0 (regras) |
| d20 (avrae) | rolagem de dados | código próprio com `random` | expressões com vantagem e crítico | MIT |
| Fontes Grenze e Alegreya (@fontsource) | visual de grimório, sem internet | fontes do sistema | embutidas no app | SIL OFL 1.1 |
| sherpa-onnx | reconhecer vozes cadastradas | pyannote, SpeechBrain | ONNX, sem token nem PyTorch extra, roda em tempo real | Apache-2.0 |
| faster-whisper + CTranslate2 | transcrição | whisper.cpp | instalou e funcionou; CUDA e CPU | MIT |
| kokoro-onnx | voz padrão | Piper | leve, ONNX, três vozes pt-BR | MIT (ver restrição abaixo) |
| piper-tts (extra) | voz alternativa | — | rápido, voz pt-BR CC0 | **GPL-3.0+** |
| pypdf | texto e campos de formulário de PDF | pdfminer, MarkItDown | lê fichas preenchíveis | BSD-3 |
| python-docx, openpyxl | Word e planilhas | MarkItDown | poucas dependências | MIT |
| Pillow + pi-heif | fotos, inclusive HEIC do iPhone | pillow-heif | só decodifica, sem codificador GPL | MIT-CMU / BSD-3 (libheif LGPL) |
| CLI `claude -p` | Claude pelo plano Pro/Max | Claude Agent SDK | já instalada; um processo por fala, sem ferramentas | proprietária (Anthropic) |
| anthropic | Claude | HTTP direto | SDK oficial | Apache-2.0 |
| ollama | modelos locais | HTTP direto | cliente oficial | MIT |
| FastAPI, uvicorn, Pydantic | API e validação | Flask | assíncrono, WebSocket | MIT / BSD-3 |
| SQLModel + SQLite FTS5 | persistência e busca | Postgres, banco vetorial | um usuário local; sem serviços extras | MIT / domínio público |
| RapidFuzz | variações do nome | wake word dedicada | a transcrição já existe; não há modelo pt-BR a manter | MIT |
| PyYAML | fichas | JSON | legível para editar à mão | MIT |
| React + Vite + TypeScript | interface | — | pedido no projeto; HTML nativo, sem biblioteca de componentes | MIT / Apache-2.0 |
| uv, pytest, Ruff, Pyright | ferramentas | pip, flake8, mypy | rápidas, lockfile reproduzível | MIT / Apache-2.0 |

Imagens de ficha vão só para o Claude: nos testes, o `qwen3-vl:8b` no Ollama passou de 10 minutos
sem responder, e o usuário avaliou o Ollama como fraco para imagens.

Não usados de propósito: serviço de wake word, Redis, Docker (acesso a áudio e CUDA ficam mais
simples no modo nativo), LangChain.

## Modelos, pesos e vozes

| Item | Licença | Observação |
|---|---|---|
| Silero VAD | MIT | vem dentro do pacote |
| pyannote segmentation 3.0 (ONNX, sherpa-onnx) | MIT | baixado do repositório do sherpa-onnx, sem token |
| WeSpeaker CAM++ (VoxCeleb) | CC BY 4.0 | segue a licença do dataset, conforme a documentação do WeSpeaker |
| Whisper (conversões CTranslate2) | MIT | baixados do Hugging Face |
| Kokoro-82M e vozes `pf_dora`, `pm_alex`, `pm_santa` | Apache-2.0 | conforme a página do modelo |
| Piper `pt_BR-faber-medium` | dataset CC0 | conforme o MODEL_CARD; outras vozes têm licenças próprias |

## Restrições conhecidas

- **GPL na voz padrão:** o kokoro-onnx é MIT, mas usa `phonemizer` e `espeak-ng` (GPL-3.0) para a
  fonética. Uso pessoal não é afetado; **redistribuir o app** exige cumprir a GPL.
- `silero-vad` depende de PyTorch. No Windows e Linux o lockfile usa a versão CPU para não baixar
  gigabytes de CUDA que o app não usa (o Whisper usa as bibliotecas do extra `cuda`).
- `kokoro-onnx` exige Python < 3.14; o projeto usa 3.12.
- Redução de ruído (`noisereduce`, extra `denoise`) fica desligada: o Whisper costuma lidar melhor
  com o áudio original. **Não foi testada.**
- Kokoro × Piper: a mesma frase nas três vozes do Kokoro e na `faber` do Piper foi transcrita
  corretamente pelo Whisper, então o teste automático não as diferencia. O Kokoro ficou como padrão
  por ser a opção prioritária do projeto e não ser uma dependência GPL direta. Naturalidade se julga
  ouvindo: compare `data/amostra_*.wav` e troque em Configuração.
- pyannote (diarização): não incluído. O cadastro prévio de vozes resolve o caso da mesa sem exigir
  token do Hugging Face, e dá nomes direto, em vez de `SPEAKER_00`.

### Modelo de voz

Medido com 4 vozes sintéticas e 24 trechos de uma narração humana (mesma voz): acertos, similaridade
mediana da narração e maior similaridade entre vozes diferentes.

| Modelo | Acertos | Narração (mediana) | Outra voz (máx.) | Por trecho |
|---|---|---|---|---|
| **WeSpeaker CAM++ LM** | 44/44 | 0,61 | 0,53 | 38 ms |
| NeMo TitaNet small | 44/44 | 0,52 | 0,46 | 36 ms |
| WeSpeaker ResNet34 LM | 43/44 | 0,53 | 0,51 | 90 ms |
| 3D-Speaker ERes2Net | 43/44 | 0,53 | 0,55 | 96 ms |

Só havia uma voz humana disponível: falta medir com o grupo real.
