# Engineering decisions

## Independent implementation

The reference README and LICENSE disagree. Build from the product requirements in a new Git history. Credit the architectural reference. Do not use upstream source or benchmark it without appropriate permission.

## Evaluate first

Freeze synthetic conversations before building tools. The first comparison measures routing and proposed next steps. Correct decisions can coexist with inaccurate replies, so later review must score grounded facts and actual database outcomes separately.

## Local inference for Phase 1

Use [Qwen2.5 0.5B Instruct GGUF](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) under Apache 2.0 and [llama.cpp](https://github.com/ggml-org/llama.cpp) under MIT. Download public weights once, anonymously, subject to [Hub rate limits](https://huggingface.co/docs/hub/en/rate-limits). No hosted inference, sign-up, payment details or metered endpoint. Keep model files local. Small quantized weights allow CPU testing but limit reasoning quality. Rebaseline if the comparison model changes.

## Keep the held-out split untouched

Cases are public for reproducibility. Avoid tuning prompts against test labels or running the test split before all comparison systems are frozen. Public availability prevents a claim of blind evaluation.

## Phase 2 model boundary

Reuse the pinned model checksum and process launcher from the benchmark. FastAPI starts one private llama.cpp process per worker. An asynchronous HTTP client ignores environment proxies and sends requests only to that process. A classifier protocol lets tests supply a substitute without starting the model. Startup reads the model file and may take several seconds.

Phase 1 revealed invented shipment facts and an unsafe request for payment details. Limit the model to a category and serve reviewed text until authoritative tools exist. This sacrifices conversational flexibility. The API is a different experiment from the baseline, which generated its own replies. Keep both paths separate.

## Infrastructure remains provisional

Check provider terms, regional access, signup, limits and licensing before adopting external services. Vercel Hobby, Neon, Render and hosted inference are candidates only. Benchmark cold starts, bundle size, connection limits and request duration before committing to a host.
