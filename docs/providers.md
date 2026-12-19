# Model providers — notes for the adapter (NOT implemented; nothing here has been called)

| | Hugging Face Inference Providers | Groq | Ollama |
|---|---|---|---|
| Endpoint | POST https://router.huggingface.co/v1/chat/completions | POST https://api.groq.com/openai/v1/chat/completions | POST http://localhost:11434/api/chat |
| Auth | Bearer token | Bearer key | none (local) |
| Model | `model` in body, optionally `model:provider` | `model` in body | `model` in body, `stream:false` |
| Usage fields | OpenAI-style `usage`; no per-request cost in body | `usage.prompt_tokens`, `completion_tokens`, timing fields | `prompt_eval_count`, `eval_count`, durations in ns |
| Limits | Free accounts must buy credits per the pricing page | Per-organisation rate limits, 429 on breach; published free-tier figures changed in Dec 2026, re-check | local hardware |

Sources: https://huggingface.co/docs/inference-providers/en/tasks/chat-completion, https://console.groq.com/docs/api-reference, https://docs.ollama.com/api/chat. Plan: one internal usage record (tokens in/out, latency, provider, cost or unknown); prices stay configurable and unknown unless set; model output is always typed "model suggestion".
