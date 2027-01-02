# Handbook and retrieval benchmark v1

The [handbook](../knowledge/) describes a fictional shop. The shipping estimates, checkout options, warranty, troubleshooting steps and specifications are synthetic design assumptions. They describe shop policies and product behavior for testing. Mentioning a service in a document does not create an API for it. Real purchases, credentials and payments have no place in this demo.

## What counts as evidence?

Consider “My parcel arrived 35 days ago. Can I still use the standard return process or appeal?” Two sections matter.

1. [Return window](../knowledge/returns-refunds.md#return-window) establishes the 30-day deadline.
2. [Late returns](../knowledge/returns-refunds.md#late-returns) explains how a human can consider an exception.

Finding just the first section gives the right deadline but misses the customer's second question. For this case that would score 1/2 on Recall@5 if the second section were missing from the top five. A citation needs to support the specific claim it accompanies.

“How long does it take?” requires clarification. A customs duty question is outside the handbook. Matching a word like “shipping” cannot establish a customs rate.

## Document contract

Each UTF-8 Markdown file has a title, category, integer version and second-level headings. Each heading begins one self-contained passage. Its ID uses the file stem, a hash and the lowercase heading with spaces replaced by hyphens. For example, `products#sku-002-wave-speaker` links to [Wave speaker](../knowledge/products.md#sku-002-wave-speaker). Product and troubleshooting headings carry catalog codes for filtering.

Index only the handbook. Keep labels, expected facts and case categories outside the search index and model input. Treat passages as evidence only. Customer records stay behind the [authenticated tools](TOOLS.md). The refund decision function always controls individual eligibility. No retrieved passage can grant access or authorize an operation.

The v1 tests pin both the question file and handbook using SHA-256 with LF line endings. The handbook digest covers each ordered filename, a zero byte, file content and another zero byte. Version any later changes explicitly, review affected labels and retain the original revision for reproduction.

## Inspect the data

From the repository root after [setup](../README.md#quick-start), run these offline checks.

```powershell
.venv\Scripts\python -m evaluation.retrieval
.venv\Scripts\python -m pytest -q tests/test_knowledge.py
```

The first command reports aggregate label counts. The second checks both splits, including every target link. Neither runs retrieval. The [loader](../evaluation/retrieval.py) defaults to development cases. Only pass the question to the future search function.

## Local embedding candidate

[MiniLM model card](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2) lists Apache 2.0, 384 dimensions and a 256 word-piece limit. Plan to count the title, heading, body and special tokens before indexing, reject overlong sections and use attention-mask mean pooling followed by L2 normalization. The [pinned revision](https://huggingface.co/sentence-transformers/all-MiniLM-L6-v2/tree/1110a243fdf4706b3f48f1d95db1a4f5529b4d41) was public and ungated during preflight.

| Artifact | Bytes | SHA-256 |
| --- | ---: | --- |
| onnx/model.onnx | 90,405,214 | `6fd5d72fe4589f189f8ebc006442dbb529bb7ce38f8082112682524616046452` |
| tokenizer.json | 466,247 | `be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037` |

The anonymous ONNX HEAD request succeeded on this machine. The downloaded ONNX bytes matched the SHA-256 from Hub metadata. The tokenizer digest was measured locally. No hosted inference, account, billing activation or card was needed. [Hub limits](https://huggingface.co/docs/hub/rate-limits) list 3,000 anonymous resolver requests per IP per five minutes, subject to change. Cache both artifacts locally, bound retries and stop on quota errors.

PyPI listed compatible Windows x64 Python 3.12 wheels for [ONNX Runtime](https://pypi.org/project/onnxruntime/) (MIT), [Tokenizers](https://pypi.org/project/tokenizers/) (Apache 2.0), [NumPy](https://pypi.org/project/numpy/) (BSD and bundled notices) and the [pgvector Python adapter](https://pypi.org/project/pgvector/) (MIT, platform independent). The [database extension](https://github.com/pgvector/pgvector/blob/master/LICENSE) ships in the existing local image. Phase 5B uses the versions pinned in [requirements.txt](../requirements.txt). See [measurements](EVALUATION.md#phase-5-results) for CPU and memory limitations. A small local corpus allows exact vector search and in-process BM25 without a separate search service.

## Local setup

Use the [database setup](DATABASE.md#first-start) first. For an existing Phase 4 installation, keep your current volume and credentials. From the project root run the following in PowerShell.

```powershell
uv pip install -r requirements.txt -r requirements-phase1.txt
docker compose up -d --wait db
.venv\Scripts\python -m backend.db.access
.venv\Scripts\python -m alembic upgrade head
.venv\Scripts\python -m backend.knowledge.artifacts
.venv\Scripts\python -m backend.knowledge.ingest
.venv\Scripts\python -m backend.knowledge.ingest
```

Expect 45 passages and zero updates on the second import. The installer verifies cached files, makes one anonymous request per missing file with a 90-second socket timeout and makes no automatic retries. The runtime never downloads weights. Stop on quota errors. A checksum mismatch requires inspection before replacing the affected cache file.

Start the [API](../README.md#start-the-local-api) after ingestion. General shop questions need no demo token. Explicit order and SKU references retain the authenticated lookup path. For product specifications use a product name such as Wave speaker. The server snapshots the handbook at startup. Restart it after approved changes and re-ingestion.

The importer uses an advisory lock and one transaction. It skips identical section records, upserts changed records and removes sections absent from the source. Review document deletions before running it. It rejects an empty handbook and duplicate IDs. A model revision change forces re-embedding. Bump the stored revision if the embedding pipeline changes independently of the weights.

## Reproduction

Stop the API before benchmarking to reduce CPU contention. Only the optional generation probe requires the Phase 1 Qwen files. The other commands need the indexed database and MiniLM.

```powershell
.venv\Scripts\python -m evaluation.embedding
.venv\Scripts\python -m evaluation.search
.venv\Scripts\python -m evaluation.answers
.venv\Scripts\python -m evaluation.generation_probe
```

The search and answer evaluators default to development. For reproduction of the frozen Phase 5 run only, use `--split test` with each of those two commands at revision `d02c4ec`. Outputs in `results/` are local and replaced on subsequent runs. Keep future tuning independent from the published test cases.
