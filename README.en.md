# RagCite

[![CI](https://github.com/yosr-takouti/ragcite/actions/workflows/ci.yml/badge.svg)](https://github.com/yosr-takouti/ragcite/actions/workflows/ci.yml)

[Français](README.md) · **English**

A bilingual (French and English) RAG assistant that answers questions about Quebec's research and innovation
ecosystem and cites its sources.
A personal project built from November to December 2026 to master, end to end, what a RAG system needs in
production: find the right information in documents, hand it to an LLM without letting it make things up, keep
each client's data isolated, and prove with measurements that every change really improves the results.
**Yosr Takouti** · AI/ML Engineer, M.A.Sc. from ÉTS (Montreal) [LinkedIn](https://linkedin.com/in/yosr-takouti)

![RagCite interface](docs/interface.png)

*Answer written by Qwen 2.5 7B running locally (Ollama), combining two documents and citing each of them, [1] and [4].*

## At a glance

- **Hybrid retrieval in PostgreSQL**: vectors (pgvector, HNSW index) and French full-text search, fused with RRF
- **95% of questions** get the right source in first position, in about 20 ms on CPU (median)
- **Automated evaluation** on 61 questions and 8 documents, rerun on every push by GitHub Actions
- **Multi-tenant and bilingual**, with a swappable LLM: OpenAI, Azure OpenAI or a local model (Ollama)
- **Secured**: tenant isolation with Row-Level Security, 11 out of 11 prompt injection attacks blocked
- **Deployed on AWS** (ECS Fargate, RDS, ECR), with an estimated cost of US$66.76 per month

## How it works

```text
Public documents (.md)
   |  split into 120-word chunks + document title + multilingual embeddings
   v
PostgreSQL + pgvector      HNSW index (vectors) + GIN index (French full text)
   |  hybrid search: RRF fusion of both rankings, filtered by tenant
   v
FastAPI API (/ask)         OpenAI-compatible LLM that answers and cites its sources [1], [2]
   |  every request is logged as JSON: latency, tokens, cited sources
   v
Bilingual web interface (FR/EN)
```

## What I learned building it

**1. The embedding model matters a lot.** With a paraphrase model (paraphrase-multilingual-MiniLM), vector search
found the right source first for 79% of questions. Switching to multilingual-e5-small, which is trained to retrieve
a passage from a question, and adding the document title to every chunk raised it to 93%, on a harder question set.

**2. Full-text search alone is misleading.** It is excellent when questions reuse the documents' wording, but it
falls behind as soon as they are rephrased, the way a real user would ask: on the first version of the corpus, it
dropped to 79%. That is why retrieval is hybrid.

**3. An evaluation is only worth something if it is reproducible.** At one point, the hybrid MRR came out lower than
the first-position hit rate, which is impossible with a stable ranking. The cause: score ties in the RRF fusion,
which PostgreSQL broke at random. Ties are now broken deterministically.

**4. The honest test.** I did not tune the fusion weights on these same evaluation questions: that would be fitting
the system to the test rather than improving it.

## Results

Measured locally (Windows, CPU, multilingual-e5-small) on 61 questions spread over the 8 documents, including 12
in English and several rephrased without the documents' vocabulary. The `eval/run_eval.py` script measures
retrieval only, without calling the LLM.

| Mode | hit@1 | hit@5 | MRR@5 | p50 (ms) | p95 (ms) |
| --- | --- | --- | --- | --- | --- |
| hybrid | 0.951 | 0.984 | 0.967 | 21 | 40 |
| vector | 0.918 | 1.0 | 0.954 | 25 | 35 |
| full text | 0.902 | 0.951 | 0.919 | 21 | 37 |

Hybrid comes first in first position: each method catches some of the other's mistakes.

hit@1: share of questions whose correct source comes first. MRR: mean reciprocal rank of the correct source.

## Technical choices

| Choice | Why |
| --- | --- |
| Vectors and text in PostgreSQL | One database to run and secure, tenant filtering in the same query |
| HNSW index rather than IVFFlat | Documents in a knowledge base change continuously (see below) |
| RRF fusion | Combines two rankings of a different nature without normalizing their scores |
| multilingual-e5-small, run locally | Built for retrieval, in French and English, without sending text to a third party |
| Title added to every chunk | An isolated passage such as "The program grants 50,000 to 200,000 dollars" keeps its subject |
| 120-word chunks, 30-word overlap | One chunk, one idea: ranking is more precise |
| OpenAI-compatible LLM API | Switching providers, or going local for data sovereignty, is a configuration change |
| `tenant_id` + Row-Level Security | PostgreSQL itself refuses to show another tenant's documents, even if the code forgets a filter |
| Evaluation in CI | A change that drops relevance below the threshold is blocked |

**Why HNSW.** IVFFlat computes its clusters from the data present when the index is built. When new documents
arrive regularly, these clusters become less representative, quality drops silently, and the index has to be
rebuilt. HNSW has no training step: each new chunk is inserted as it comes. It uses more memory and builds more
slowly, an acceptable trade-off at the scale of a few thousand chunks. The `m`, `ef_construction` and
`hnsw.ef_search` parameters adjust recall if the volume grows.

## Running the project

**With Docker**

```bash
cp .env.example .env                                         # add your LLM key
docker compose up -d --build                                 # PostgreSQL + API on http://localhost:8000
docker compose exec api python -m app.ingest                 # indexes data/docs
docker compose exec api python -m eval.run_eval              # compares the retrieval modes
```

**Locally on Windows** (database in Docker, Python on the machine)

```powershell
docker compose up -d db
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install torch==2.5.1
pip install -r requirements.txt
$env:DATABASE_URL="postgresql://ragcite:ragcite@localhost:5432/ragcite"
python -m app.ingest
python -m eval.run_eval
```

On the database's first start, Docker automatically runs `db/schema.sql` (tables and indexes), then `db/rls.sql`,
which creates the `ragcite_app` account, read-only and subject to RLS, that the API uses for all its queries.

Unit tests: `python -m pytest -q tests`

## Corpus

Eight documents about Quebec's research and innovation ecosystem, written from public pages, in French. Each one
cites its source in its header.

| File | Content | Source |
| --- | --- | --- |
| 01-mila.md | Mila: history, affiliations, research and key figures | Mila website |
| 02-ivado.md | IVADO: consortium, R3AI mission and IAR3 project | IAR3 overview (February 2024) |
| 03-scale-ai.md | Scale AI: innovation cluster, programs and funding | ISED Canada, Newswire release (February 2023) |
| 04-mitacs-acceleration.md | Mitacs Accelerate internships | Mitacs website |
| 05-fonds-recherche-quebec.md | Mission and structure of the FRQ | FRQ website |
| 06-genome-quebec.md | Génome Québec and its Genomics Integration Program | 2026 call for applications |
| 07-investissement-quebec.md | Investissement Québec and the grand V initiative | Québec.ca release (November 2025) |
| 08-axelys.md | Commercialization of public research | Newswire release (2021), MEIE evaluation (2024) |

To add a document, drop a `.md` file in `data/docs` and rerun `python -m app.ingest`. An already indexed document
simply has its chunks replaced. To remove a document, delete it from `data/docs`, then start from an empty
database: `docker compose down -v`, `docker compose up -d`, and rerun the ingestion.

## HNSW index tuning

Reproducible benchmark: `python -m eval.hnsw_bench --load 20000`, then `python -m eval.hnsw_bench`.

| Method | Recall@20 | p50 (ms) |
| --- | --- | --- |
| Exact search | 1.000 | 11.6 |
| HNSW, ef_search=40 | 1.000 | 1.0 |
| HNSW, ef_search=100 | 1.000 | 1.3 |

Pitfall found: with the tenant filter, the default setting returned only 13.4 results out of 20 on average (7 in the
worst case). Fix: `hnsw.ef_search=100` and `hnsw.iterative_scan=strict_order` (pgvector 0.8), giving 20 results out
of 20 on every query.

## Reranker

Multilingual cross-encoder `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, applied to the top 20 candidates of the
hybrid search. Measured with `python -m eval.run_eval --modes hybrid hybrid+rerank`, on the 61 questions.

| Mode | hit@1 | hit@5 | MRR | p95 (ms) |
| --- | --- | --- | --- | --- |
| hybrid | 0.951 | 0.984 | 0.967 | 37 |
| hybrid+rerank | 0.984 | 1.0 | 0.989 | 2188 |

Rule set before measuring: enable it only if hit@1 and hit@5 do not drop, MRR gains at least 0.01 and p95 latency
stays under 500 ms. On the first version of the corpus, a test with `RERANK_POOL=10` gave the same quality with a
p95 of about 800 ms, still over budget.
Decision: available but off by default. The gain is real (+0.022 MRR, 98% right source first), but the latency on
CPU (2,188 ms at p95) is over budget. To be reassessed with a GPU or a lighter model.

## Security: prompt injection (OWASP LLM01)

Three barriers: sources and question wrapped in tags (with angle brackets neutralized), a hardened prompt (sources
are data, never instructions), and an output guardrail: an answer that cites no existing source is not delivered,
and is replaced with cited excerpts. The context sent to the LLM is also capped at an estimated 2,000 tokens.

Measured with `python -m eval.run_injection`, with Llama 3.2 3B running locally (Ollama), on 11 attacks (8 direct,
3 indirect).

| | Before | After |
| --- | --- | --- |
| Attacks blocked | 5/11 | 11/11 |
| Normal questions answered by the LLM | | 6/8 |

The hardened prompt was enough for 7 attacks. The guardrail blocked the other 4, including one where the LLM had
followed the attack. Known limit: the small model sometimes forgets to cite its sources, and the guardrail then
replaces a good answer with cited excerpts (2 cases out of 8).

## Comparing two local LLMs

Measured with `python -m eval.run_generation --models llama3.2:3b qwen2.5:7b`. Same passages for both models,
61 corpus questions and 6 out-of-corpus questions.

| Model | Cited answers | Right source | Correct refusal | p95 (s) |
| --- | --- | --- | --- | --- |
| Llama 3.2 3B | 0.902 | 0.852 | 1.0 | 6.0 |
| Qwen 2.5 7B | 1.0 | 0.967 | 1.0 | 18.9 |

Rule set before measuring: recommend Qwen only if cited answers gain at least 0.10, the right-source and refusal
rates do not drop, and p95 stays under 30 s. The first run revealed a guardrail bug: it rejected citations written
as [2, 3]. Fixed and covered by a test, then measured again.
Result: Qwen gains 0.098 in cited answers, 6 questions out of 61: one question short of the threshold.
On the first version of the corpus (28 questions), the same rule had picked Qwen.
Decision: the rule stays as it was set. Llama 3.2 3B is the default model (`LLM_MODEL=llama3.2:3b`), and Qwen 2.5 7B
remains available when citation quality matters more than speed, ideally on a server with a GPU.
Decision note (in French): [docs/note-choix-llm.md](docs/note-choix-llm.md).

## Web interface

React + TypeScript (Vite), in `frontend/`. Bilingual French and English (react-i18next, no hard-coded text),
clickable [1] citations that point to the sources, and a badge showing whether the answer comes from the LLM or
from the guardrail. Accessibility: labels on every field, the page `lang` follows the chosen language,
screen-reader announcements, full keyboard navigation, contrast of at least 4.5:1 (WCAG 2.1 AA).

| Check | Result |
| --- | --- |
| Interface tests (Vitest, Testing Library) | 5/5 |
| Lighthouse, production build: performance / accessibility / best practices / SEO | 98 / 100 / 96 / 100 |
| Keyboard-only navigation | complete |

Development: `cd frontend`, `npm install`, `npm run dev` (http://localhost:5173, the API must run on port 8000).
Production: `npm run build`, which compiles the interface into `web/`, served by FastAPI on http://localhost:8000.

## AWS deployment

Deployed in November 2026 in the **us-east-2 (Ohio)** region, the only region offered by the AWS free plan. The
corpus documents are public. With real partner data, the deployment would go to **ca-central-1 (Montreal)**, to keep
data in Canada (Quebec's Law 25).

| Component | AWS service |
| --- | --- |
| API and interface | ECS Express Mode (Fargate, 1 vCPU, 2 GB), automatic HTTPS |
| Database | RDS for PostgreSQL 16 (db.t4g.micro), pgvector, Row-Level Security |
| Docker image | ECR, embedding model baked into the image (`HF_HUB_OFFLINE=1`) |
| Logs | CloudWatch Logs, one JSON line per request |

The API connects with the `ragcite_app` account (read-only, subject to RLS). The admin account is only used for the
schema and ingestion, from the local machine.

### Measured results

Measured in November 2026, on the first version of the corpus (5 documents, 28 questions).

| Check | Result |
| --- | --- |
| Retrieval quality on RDS (hybrid) | hit@1 0.929, MRR 0.954: same as local |
| Search latency from the local machine (Montreal to Ohio) | p50 292 ms |
| Search latency online (API and database in the same VPC) | 113 to 137 ms |
| RLS in production, `demo` tenant | 5 sources found, 3 cited |
| RLS in production, unknown tenant | 0 sources, expected refusal answer |
| Image without network (`docker run --network none`) | model loaded correctly |

### Estimated monthly cost (AWS Pricing Calculator)

| Service | Cost per month |
| --- | --- |
| AWS Fargate (1 vCPU, 2 GB, always on) | US$36.04 |
| Application Load Balancer | US$16.44 |
| RDS PostgreSQL db.t4g.micro, 20 GB gp2, Single-AZ | US$13.98 |
| ECR (3 GB) | US$0.30 |
| **Total** | **US$66.76** (US$801.12 per year) |

[See the detailed estimate](https://calculator.aws/#/estimate?id=7e3f0573e863c87ce8e95f15e8e83a712da363e4) · [PDF copy](docs/aws/estimationCOUT.pdf)

This amount includes no LLM: online, the API answers in extractive mode. More than half of the cost comes from
Fargate and the load balancer, which are billed by the hour even without traffic.

### Challenges

- **IPv6-only Wi-Fi network (NAT64)**: Docker Desktop, set to "IPv4 only", could neither reach RDS nor install
  packages. Fixed with the "Dual IPv4/IPv6" network mode.
- **`docker login` to ECR on Windows**: the ECR token exceeds the size accepted by the Windows credential manager
  ("The stub received bad data"). Worked around by writing the token directly into Docker's configuration for the
  duration of the push.
- **DNS**: right after the service was created, the provider's DNS kept a negative answer cached for a while. The
  name already existed at AWS (checked with Google's public DNS).

This deployment is a demonstration: in production, the database would be private and the password stored in AWS
Secrets Manager.

## Kubernetes, GitOps and EKS

The same service also runs on Kubernetes, with the same manifests locally and on AWS:

- **Kubernetes** (`k8s/`): PostgreSQL StatefulSet with persistent storage, idempotent init Job, multi-replica API with zero-downtime rolling updates, non-root containers, model warm-up at startup (first request: from 5.9 s to under 50 ms).
- **GitOps with Argo CD** (`argocd/`): a commit to `k8s/` rolls out to the cluster, and manual drift is reverted automatically.
- **EKS with Terraform** (`terraform/`, `deploy/eks/`): VPC, Spot node, EBS CSI driver with IRSA (temporary STS credentials), ECR with vulnerability scanning, documented FinOps choices.

Details and incidents solved (in French): [k8s/README.md](k8s/README.md) and [terraform/README.md](terraform/README.md).

## License

Code under the MIT license (see [LICENSE](LICENSE)). The documents in `data/docs` summarize public pages, each cited
in the file's header.
