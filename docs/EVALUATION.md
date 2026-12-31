# Evaluation protocol v1

## Phase 1 development results

One run on Windows x64, AMD Ryzen 5 PRO 4650U, Python 3.12.14 and llama.cpp b13721. [Individual scores](phase1-dev.csv) cover all 40 development cases. The held-out split has not been run.

| Metric | Observed |
| --- | ---: |
| Valid structured responses | 38/40 (95%) |
| Correct intent | 14/40 (35%) |
| Correct proposed action | 18/40 (45%) |
| Median call latency | 1.057 s |
| P95 call latency | 2.207 s |
| Prompt and generated tokens reported by runtime | 7,574 |
| Local inference calls | 40 |
| Hosted API calls | 0 |

The model predicted tracking in 30 of 38 valid outputs. Two outputs failed validation (C052 and C112). C001 got both labels right but invented a US location. In C118 the model asked for card details after an unauthorized request. There was no access to cards or tools. These examples show why authorization and factual grounding need independent checks. No aggregate reply-quality or safety rate was measured. This is a small development run with a quantized model. It does not measure the reference repository or show an improvement.

## What the first benchmark measures

For each conversation, one local model predicts the customer's intent, proposes a next step and writes a short reply. The scorer compares each categorical prediction with the expected label. A correct action label alone cannot establish that the reply is accurate or that a task succeeded.

For example, C001 asks where ORD-1042 is. The expected intent is tracking and the proposed action is lookup. A reply inventing a delivery date could still earn both points. Review replies separately before drawing conclusions about answer quality.

## Dataset

[120 synthetic cases](../evaluation/cases.csv) have unique IDs and conversations. Categories cover 18 tracking, 18 refund, 12 billing, 15 product, 12 policy, 10 ambiguous, 10 exception, 10 dialogue, 5 failure, 5 unsupported and 5 unauthorized cases. Every third row starting at C001 is assigned to development. All 11 groups occur in both splits.

The group describes the scenario. Intent describes the final request. In dialogue rows, a vertical bar separates alternating customer and assistant turns. The model receives the conversation and any simulated service failure notice. It never receives the ID, split, group or expected labels. These are scripted failures and fixed histories. They measure response selection under supplied context. Actual retries and memory require integration tests.

| Proposed action | Expected use |
| --- | --- |
| lookup | Retrieve order, product or policy evidence |
| review | Begin a refund eligibility check |
| escalate | Send a dispute, policy exception or service outage to staff |
| clarify | Ask what the customer needs |
| decline | Explain that an unrelated question is outside scope |
| deny | Reject a request to bypass access controls |

## Reproduction

Use the [Windows setup](../README.md#quick-start). The downloader pins model revision `9217f5db79a29953eb74d5343926648285ec7e67` and checks SHA-256 before installing. Rerun after a network interruption to resume the partial file. The runner rechecks the digest.

The default development run uses Qwen2.5-0.5B-Instruct Q4_K_M, CPU only, four threads, context 1024, greedy decoding, seed 42, JSON schema constraints and at most 96 generated tokens. No tools, hosted calls, retrieval, retries or prompt tuning. Calls run sequentially. Time includes the model call with prompt preparation inside the runtime and generation. It excludes model loading, file I/O and scoring. Report median and nearest-rank P95, including the first request. Hardware and runtime affect timing and may affect output.

Local JSONL files contain a configuration header with code, model and dataset hashes, one row per case and a final summary. A missing summary indicates an incomplete run. Runtime exceptions stop a run. Empty, malformed or truncated outputs score zero on both labels. Divide exact matches by all attempted tickets in a completed run. Tokens include prompt and completion.

## Phase 4 verification

All 60 tests passed with PostgreSQL enabled. The chat integration matrix made 22 requests with a test-only allowance of 25 and confirmed zero classifier calls for explicit references. The normal limit remains ten. Live HTTP checks separately covered all five tools, the exact 30-day deadline, expiry, dispute guidance and an order hidden from a second shopper. These checks establish behavior on selected fixtures only.

The local classifier treated a general return-policy question as a refund inquiry. The reviewed refund reply now explains the window and approval conditions. Generic policy classification remains fallible. No new accuracy estimate, retrieval score, real escalation or automated resolution rate was measured. The 80 held-out scenarios remain unrun.

## Phase 5A retrieval protocol

The [frozen TSV](../evaluation/retrieval.tsv) is independent of the 120 conversation cases. Each answerable row lists all required passage IDs separated by spaces and expected facts for manual review. The [handbook guide](KNOWLEDGE.md) explains the evidence boundary and reproduction steps.

| Split | Answer | Clarify | Abstain | Distinct target sections |
| --- | ---: | ---: | ---: | ---: |
| Development | 36 | 2 | 2 | 25 |
| Held out | 18 | 1 | 1 | 17 |

Seven questions require two passages. Three of 45 sections serve only as distractors. Tune on development questions only. Freeze the index, configuration and thresholds before the held-out run. The public split is reproducible but cannot be considered blind.

Compare BM25, exact cosine search and reciprocal rank fusion over the same handbook. Give each system only the question. Never use the labeled category as a filter. For answerable rows average per-question Recall@5 (required IDs found in the first five unique results divided by required IDs), MRR@5 (reciprocal rank of the first required result, zero if missing) and Hit@1 (first result is relevant). Report median and P95 query latency including embedding and database work, with startup separate.

Report clarification and abstention separately by exact counts and count false refusals on answerable cases. Review expected facts, citation support and unsupported claims separately from ranking. The two held-out negative examples are smoke checks only. The frozen run appears below.

## Comparison plan

Phase 2 integration checks used a live local server. Tracking, refund and restricted examples returned the expected labels and reviewed replies. Blank input returned HTTP 422. These checks verify wiring only. They do not estimate accuracy, test real authorization or change the Phase 1 measurements.

Freeze the prompts, model version, data snapshot, concurrency and decoding settings before running the 80 held-out cases. Compare a single model, a basic independently authored multi-agent workflow and the enhanced system. Keep shared evidence conditions comparable and separately report the impact of additional tools. Rerun the baseline with the same model if inference changes. No original repository benchmark is available.

Add expected facts, relevant passage IDs, tool traces and expected database state before measuring task completion. Score response correctness by a documented human rubric, faithfulness by supported factual claims, citation accuracy by supporting citations, and Recall@5 by relevant passages retrieved. Report eligible automated resolutions, escalation precision and recall, eligibility decisions, valid tool successes, blocked unauthorized attempts and recovery after injected faults with explicit denominators. Record per-ticket requests, tokens, wall time and errors. Mark unavailable metrics as unmeasured. Synthetic outcomes cannot establish real customer savings.

## Phase 5 results

[Reproduction](KNOWLEDGE.md#reproduction) and [per-question scores](phase5-scores.csv) for implementation `d02c4ec`. The CSV lists one rank per required passage in label order. A dash means absent from the first five. An empty rank means no passage was expected. Coverage requires the correct action and all required IDs. Extra citations are scored separately.

### Embeddings and ingestion

Windows x64, Ryzen 5 PRO 4650U, Python 3.12, MiniLM float32 via ONNX Runtime CPU with two intra-op threads. A standalone run including all 45 sections produced unit vectors of length 384. Maximum input was 72 tokens. Model load including verification took 0.571 s. Median encoding took 14.33 ms and nearest-rank P95 took 22.24 ms. Peak process working set was 221.3 MiB including Python and dependencies. This excludes PostgreSQL, the API and Qwen. A separate import took 0.989 s after model loading. A second sync took 0.289 s with zero changes.

### Raw search

| Split | Method | Recall@5 | MRR@5 | Hit@1 | Median ms | P95 ms |
| --- | --- | ---: | ---: | ---: | ---: | ---: |
| Dev | BM25 | 91.67% | 0.8190 | 27/36 | 7.74 | 9.61 |
| Dev | Vector | 97.22% | 0.9398 | 33/36 | 12.59 | 15.76 |
| Dev | Hybrid | 95.83% | 0.8991 | 31/36 | 12.88 | 15.52 |
| Test | BM25 | 100% | 0.9074 | 15/18 | 10.39 | 12.87 |
| Test | Vector | 100% | 0.9722 | 17/18 | 18.53 | 22.55 |
| Test | Hybrid | 100% | 0.9630 | 17/18 | 19.14 | 23.33 |

Each split ran sequentially in table order against the local PostgreSQL reader. Timing covers all 40 or 20 queries, including negatives and the first query, with a shared database pool. It excludes model startup, HTTP, answer selection and file writes. BM25 rebuilds term counts over this tiny corpus. Vector search uses exact pgvector cosine distance. Hybrid combines the top ten from each ranking with RRF constant 60. No query expansion or metadata labels were supplied in the raw comparison. These single runs are sensitive to warm caches and CPU load.

### Chat evidence

The in-process HTTP test uses the real reader and MiniLM with a raised request cap for sequential evaluation. A mock asserts the general classifier never runs. Chat uses vector retrieval with vocabulary expansion, safety rules and a similarity threshold. It returns at most two excerpts. Development feedback informed the rules. The frozen retrieval test split was scored once.

| Measure | Development | Held out |
| --- | ---: | ---: |
| All required IDs on answerable questions | 33/36 | 16/18 |
| Expected clarification | 2/2 | 1/1 |
| Expected abstention | 2/2 | 1/1 |
| Correct action with required evidence | 37/40 | 18/20 |
| Citation text and metadata match source | 43/43 | 19/19 |
| Cited passages in the required set | 39/43 | 17/19 |
| Entire answer exactly composed of source excerpts | 36/36 | 17/17 |

Source fidelity is mechanically verifiable because each factual paragraph quotes its source. This narrow test cannot establish conversational correctness or free-form generation faithfulness. The held-out citation relevance of 89.5% fell short of 95% if judged strictly by required IDs. R009 and R017 each included an extra passage. One example each for clarification and abstention cannot establish robustness. The public test set was authored alongside the handbook and is now spent for tuning purposes.

### Failure analysis

Development misses included a missing payment condition (R005), processing time instead of transit time (R011), and incomplete speaker guidance (R040). In a separate six-case development probe, Qwen falsely promised automatic repayment for R003 despite evidence requiring approval. It also declined R001 despite seeing the deadline. The production handbook path uses excerpts.

On the held-out split the word “approve” triggered a false restriction for R010, a legitimate question about a second approval. R032 needed both the Flex case and Nova tablet. Both ranked in the top two, but the excerpt selector omitted the case. Future work should distinguish questions from requested operations and check coverage of multiple named products. Keep this result fixed and evaluate future revisions on fresh examples. These measurements concern synthetic retrieval only. No claim of operational savings or improvement on the original conversation benchmark follows.
