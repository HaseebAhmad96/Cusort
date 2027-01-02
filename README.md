# Cusort

**Can a support assistant choose a safe next step for an online shopper?**

Cusort is an independent AI engineering portfolio project by Haseeb Ahmad. It tracks simulated orders and answers handbook questions with citations. Customers can save conversations, submit simulated refund requests and follow up after a staff decision.

The **local FastAPI demo** now checks orders, shipments, stock, payment status and refund eligibility against a synthetic PostgreSQL shop. No tool writes financial records or approves requests. Use synthetic data only.

## Try human review

Follow the [Phase 7 walkthrough](docs/APPROVALS.md) to create a conversation, ask **Can I return it?** after tracking an order, and submit an explicit request. Review the evidence as a separate staff user. Restart the API and ask **What happened to my refund?** The answer comes from the linked ticket and decision. The demo uses synthetic records and never transfers funds.

## Try a multi-step request

The [LangGraph walkthrough](docs/ORCHESTRATION.md) shows how to ask **Is ORD-2041 eligible for a refund and what is the return window?** as the demo owner. The supervisor combines a scoped eligibility check with cited policy evidence. The response records the steps and flags human review. No request is submitted.

The [Phase 6 comparison](docs/EVALUATION.md#phase-6-results) covers 60 synthetic scenarios and three workflows. The enhanced graph passed all 20 held-out checks. Additional paraphrases exposed routing gaps, so treat the benchmark as regression coverage. See [individual scores](docs/phase6-scores.csv).

## Try a cited answer

After the [Python setup](#quick-start) and [local database setup](docs/DATABASE.md#first-start), [index the handbook](docs/KNOWLEDGE.md#local-setup) and start the API. Ask **What is your return policy?** without a token. Chat quotes the shop handbook and returns versioned passage IDs. Individual orders still require authentication.

On a [20-question held-out retrieval benchmark](docs/EVALUATION.md#phase-5-results), the chat route covered the required evidence or fallback on 18 questions. Two failures involved overblocking and incomplete evidence. This is a small synthetic test.

## Try an order lookup

Follow the [five-tool walkthrough](docs/TOOLS.md) to start the database and API and generate local demo tokens. Ask **Track ORD-1042** as CUS-011 to see the shipment. Then ask **Refund ORD-2042** to check a return exactly at the 30-day limit. Explicit reference lookups work without model downloads.

## Try customer isolation

[Start the local PostgreSQL demo](docs/DATABASE.md) and query order `ORD-1042` as two different shoppers. Only the owner sees the tracking code. This exercise requires Docker and the Python environment below. It works without downloading the language model.

## Quick start

Use Windows x64 with [uv](https://docs.astral.sh/uv/) and Python 3.12. Run from the repository root in PowerShell.

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements-phase1.txt -r requirements.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check backend evaluation migrations tests
```

The default tests require no model or database. See [database tests](docs/DATABASE.md#tests-and-migrations) for the full suite. For inference, download the pinned [Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) (491 MB) and [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13721) (28 MB) once. No provider account or paid service is needed.

```powershell
.venv\Scripts\python -m evaluation.download
$ErrorActionPreference='Stop'
$url='https://github.com/ggml-org/llama.cpp/releases/download/b13721/llama-b13721-bin-win-cpu-x64.zip'
curl.exe -fLsS --retry 2 --max-time 300 $url -o .models/llama.zip
if ((Get-FileHash .models/llama.zip).Hash -ne '70a96c31253011ed1950834ecb530e59a69054539a57d09ac87f83ca1ceea9a4') { throw 'Runtime checksum mismatch' }
Expand-Archive .models/llama.zip .models/llama -Force
.models\llama\llama-server.exe --version

```

## Start the local API

For greetings and broad order classification, use the Qwen setup above. Handbook queries use local MiniLM and PostgreSQL. Missing handbook resources return HTTP 503. For order or product lookups, complete the [database and token setup](docs/TOOLS.md#local-walkthrough) first. Start one worker from the project root.

```powershell
.venv\Scripts\python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000 --no-access-log
```

Open [Swagger UI](http://127.0.0.1:8000/docs) or try a synthetic message in a second terminal.

```powershell
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/v1/chat -ContentType 'application/json' -Body '{"message":"What is your return policy?"}'
```

Stop with Ctrl+C. Keep this demo on loopback. Health reports API liveness independently of the model and database. See [API behavior and limits](docs/ARCHITECTURE.md#phase-2-local-api).

## Reproduce the Phase 1 benchmark

Run the benchmark separately with the API stopped. A temporary server binds only to the loopback interface and shuts down when the run ends.

```powershell
.venv\Scripts\python -m evaluation.baseline --limit 3
.venv\Scripts\python -m evaluation.baseline
```

The full default run scores 40 development cases. Inspect individual predictions in the local `results/` directory. Keep the 80 test cases reserved for the final comparison.

## Explore

- [Synthetic handbook and retrieval benchmark](docs/KNOWLEDGE.md) with 45 sections and 60 labeled questions. Includes setup and reproduction instructions.
- [Evaluation protocol and measurements](docs/EVALUATION.md)
- [Dataset](evaluation/cases.csv) and [scorer](evaluation/baseline.py)
- [Requirements](docs/REQUIREMENTS.md) and [architecture diagrams](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md), [progress](docs/PROGRESS.md) and [decisions](docs/DECISIONS.md)
- [Contributions and attribution](docs/CONTRIBUTIONS.md)

## Acknowledgment

[Syed Sarim Abbas's customer support project](https://github.com/SyedSarimAbbas/E-Commerce-AI-Customer-Support-Agent) inspired the initial architecture discussion. Cusort was developed independently. External tools and model weights remain subject to their respective licenses.
