# Cusort

**Can a support assistant choose a safe next step for an online shopper?**

Cusort is an independent AI engineering portfolio project by Haseeb Ahmad. The planned application will track simulated orders, answer policy questions with citations and route refund requests for human approval.

The current release is a **local evaluation benchmark**. It tests one model on synthetic support messages. The backend, dashboard and deployment are planned.

## Quick start

Use Windows x64 with [uv](https://docs.astral.sh/uv/) and Python 3.12. Run from the repository root in PowerShell.

```powershell
uv venv --python 3.12 .venv
uv pip install -r requirements-phase1.txt
.venv\Scripts\python -m pytest -q
.venv\Scripts\ruff check evaluation tests
```

The tests require no model. For inference, download the pinned [Qwen model](https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF) (491 MB) and [llama.cpp CPU runtime](https://github.com/ggml-org/llama.cpp/releases/tag/b13721) (28 MB) once. No provider account or paid service is needed.

```powershell
.venv\Scripts\python -m evaluation.download
$ErrorActionPreference='Stop'
$url='https://github.com/ggml-org/llama.cpp/releases/download/b13721/llama-b13721-bin-win-cpu-x64.zip'
curl.exe -fLsS --retry 2 --max-time 300 $url -o .models/llama.zip
if ((Get-FileHash .models/llama.zip).Hash -ne '70a96c31253011ed1950834ecb530e59a69054539a57d09ac87f83ca1ceea9a4') { throw 'Runtime checksum mismatch' }
Expand-Archive .models/llama.zip .models/llama -Force
.models\llama\llama-server.exe --version

```

Run the benchmark offline. A temporary server binds only to the loopback interface and shuts down when the run ends.

```powershell
.venv\Scripts\python -m evaluation.baseline --limit 3
.venv\Scripts\python -m evaluation.baseline
```

The full default run scores 40 development cases. Inspect individual predictions in the local `results/` directory. Keep the 80 test cases reserved for the final comparison.

## Explore

- [Evaluation protocol and measurements](docs/EVALUATION.md)
- [Dataset](evaluation/cases.csv) and [scorer](evaluation/baseline.py)
- [Requirements](docs/REQUIREMENTS.md) and [architecture diagrams](docs/ARCHITECTURE.md)
- [Roadmap](docs/ROADMAP.md), [progress](docs/PROGRESS.md) and [decisions](docs/DECISIONS.md)
- [Contributions and attribution](docs/CONTRIBUTIONS.md)

## Acknowledgment

[Syed Sarim Abbas's customer support project](https://github.com/SyedSarimAbbas/E-Commerce-AI-Customer-Support-Agent) inspired the initial architecture discussion. Cusort was developed independently. External tools and model weights remain subject to their respective licenses.
