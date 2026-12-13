# Modelos

`scripts/download_models.py` grava em `models/`. Depois disso o áudio funciona sem internet.

| Modelo | Tamanho aproximado | Quando é baixado |
|---|---|---|
| Kokoro `kokoro-v1.0.onnx` + `voices-v1.0.bin` | 355 MB | sempre |
| Whisper `small` | 0,5 GB | padrão (CPU) |
| Whisper `large-v3-turbo` | 1,6 GB | `--whisper large-v3-turbo` (GPU) |
| Whisper `medium` | 1,5 GB | `--whisper medium` |
| Piper `pt_BR-faber-medium` | 60 MB | `--piper`, após `uv sync --extra piper` |
| WeSpeaker CAM++ (voz) | 29 MB | sempre |
| pyannote segmentation 3.0 (separar falantes, MIT) | 6 MB | sempre |
| Vozes Piper `cadu`, `jeff` (CC0) e `edresson` (CC BY 4.0) | 60 MB cada | opcional, `piper.download_voices` |
| Silero VAD | — | vem com o pacote |

O Ollama baixa os modelos dele com `ollama pull <modelo>`.

Para gerar outra voz ou modelo do Kokoro, veja
[kokoro-onnx](https://github.com/thewh1teagle/kokoro-onnx/releases/tag/model-files-v1.0).

## Vozes

Kokoro: `pm_santa` (Thorin), `pm_alex`, `pf_dora`. Defina `voice` na ficha ou em Configuração.
