# Environment validation: WebArena-Verified shopping (2026-11-07)

Local run on Windows 11 with Docker Desktop (WSL2; Docker data on `E:\DockerData`), headless Chrome through Playwright. No LLM calls. Raw outputs are in `results/webarena_env_check.json` and `results/message_race.json`. Scripts: `spikes/webarena/validate_env.py` and `spikes/webarena/message_race.py`.

## Setup

- Image: `am1n3e/webarena-verified-shopping:latest`, 19.5 GB on disk (5.4 GB compressed download).
- Start: `docker run -d --name webarena-verified-shopping -p 7770:80 -p 7771:8877 am1n3e/webarena-verified-shopping`
- Memory: about 1.2–1.3 GiB while running. Docker can use 15.5 GiB, so several copies could run side by side.

## Results

| Check | Result |
|---|---|
| Pages | Home 0.08 s, search 0.19 s, product 0.69 s on first load; warm loads under 0.25 s |
| Accessibility-tree size (about chars / 4) | Home ~3.1k tokens, search ~4.7k, product ~1.3k, cart ~0.8k |
| 8 tabs at once in one context | 1.03 s wall clock against 3.8 s if loaded one by one; no errors |
| Fresh test customer per run | Registration through the UI succeeded in 2.4 s |
| Reset | env-ctrl in this image has no data-reset endpoint (only `/status`, `/init`, `/start`, `/stop`, `/restart`). Deleting and recreating the container restores the image state; it was ready again 17.9 s later |

## Unexpected finding: success messages go missing under concurrent writes

One fresh customer per trial; 4 simple products added either one after another or from 4 tabs at once.

| Trial | Mode | Success message seen | Items in cart |
|---|---|---:|---:|
| 1 | one after another | 4/4 | 4 |
| 1 | concurrent | 2/4 | 4 |
| 2 | one after another | 4/4 | 4 |
| 2 | concurrent | 3/4 | 4 |
| 3 | one after another | 4/4 | 4 |
| 3 | concurrent | 3/4 | 4 |

Every write went through, but under concurrency some tabs never showed the confirmation. An agent watching those tabs could conclude the add failed and repeat it, which is the duplicate-write failure in H4/H5. The cause is not confirmed; a likely one is that Magento's session-stored messages are consumed by whichever tab renders first. Three trials of 4 items is a small sample.

## Implications for the design

1. Page loads are fast, so wall-clock time will be dominated by LLM calls. Any speedup has to come from issuing model calls in parallel: sub-agents in (c), or several actions per call in (b).
2. Observation sizes fit the budget assumptions (about 1–5k tokens per step on this site).
3. A fresh customer per run isolates carts cheaply. Recreating the container (about 18 s) is the fallback for writes that touch shared data such as reviews.
4. Sail serves image input for Kimi K3, GLM-5.3-Flash, DeepSeek V4.1 Flash, and Gemma 4 31B (from `GET /v1/models`), so screenshot runs do not need Fireworks.
5. Wikipedia needs about 100 GB of data, so it is not the light site the proposal assumed. Shopping should be the first site.
