# MicroPerf-Bench → Harbor Adapter

## Overview

[MicroPerf-Bench](https://github.com/zyzcjnb/microperf) evaluates coding agents on system-level performance optimization. Each task hands the agent a microservice system with an injected performance anti-pattern and asks it to make the system faster without changing its API or behavior. The verifier rebuilds and load-tests the agent's version next to the injected (degraded) version and the original (reference) version, and scores how much of the gap between them the agent closed.

- **Source paper:** [Benchmarking Coding Agents for System-Level Performance Optimization](https://arxiv.org/abs/2610.29695) (arXiv:2610.29695)
- **GitHub:** [zyzcjnb/microperf](https://github.com/zyzcjnb/microperf), pinned at `89c3088a4561890b11a3fe60fb9d1c2038a4214f`
- **License:** MIT
- **Task count:** 18 of the 65 upstream instances: hotel (10) and martian-bank-demo (8). The other five systems are not adapted yet (see Notes & Caveats).
- **Metric:** MicroPerf score S in [0, 100]; the Harbor reward is S / 100.

## What is MicroPerf-Bench?

MicroPerf-Bench injects performance anti-patterns (for example chatty communication, nano-service splitting, hub topologies, shared-database serialization and cache misuse) into seven open-source microservice systems, giving 65 instances. For each instance the agent gets the injected system and a two-hour budget, and may change code logic, service architecture and topology, but not resource limits, replica counts or configuration parameters.

The paper scores an instance from three mean end-to-end latencies under a fixed mixed workload: L_D for the injected (degraded) system, L_R for the un-injected reference (`strong-base`), and L_O for the agent's version:

```
S = clamp(100 · (L_D − L_O) / (L_D − L_R), 0, 100)
```

Each latency is the mean of three load-test runs. S is 0 if the agent's version fails to build or run, or if its error rate exceeds the degraded system's by more than one percentage point. The paper additionally applies functional API tests and a manual fairness audit; neither is in the public release (see Notes & Caveats).

## Adapter Features

- **Task generation from an upstream checkout:** clones `zyzcjnb/microperf` (or uses `--microperf-root`), and writes one task per injected instance of the adapted systems. Task names are `microperf/microperf-<system>-<variant>`, e.g. `microperf/microperf-hotel-c2`.
- **Prompt:** the instruction is upstream's `agents/prompt.txt` verbatim, with `{work_dir}` set to `/workspace/system`.
- **Docker-in-Docker environment:** the whole microservice stack runs inside the task container (`main`, privileged, Ubuntu 22.04 with Docker and Compose). The Docker daemon starts at container boot, so the agent can build and run the system with `docker compose` as on upstream's host.
- **Separate verifier container:** `[verifier] environment_mode = "separate"`. After the agent finishes, `/workspace/system` is collected as an artifact and graded in a fresh container with its own Docker daemon and image store. Nothing the agent left running, and no image it retagged, can affect the measurement.
- **Measurement ported from upstream `scripts/benchmark.sh`:** `tests/runners.sh` reproduces upstream's `run_hotel` (wrk2, 4 threads, 100 connections, 60 s at 5,000 req/s, mixed workload) and `run_martian` (locust, 60 users, 60 s). The verifier measures degraded, reference and agent versions three times each, in that order, in the same verifier run.
- **Integrity checks before measuring the agent's version:**
  - load-generator binaries and workload scripts always come from the pristine copy;
  - `tests/compose_guard.py` rejects compose files that reach outside the version's directory (build contexts, Dockerfiles, bind mounts, env files, configs, secrets), or use privileged mode, capabilities, devices, security options or host namespaces, and checks that martian's `locust` service is unchanged;
  - compose files are always named with `-f`, so an added `compose.yaml` or override file changes nothing;
  - symlinks that leave the workspace fail the agent's version.

  None of the 54 upstream versions used here (18 tasks × degraded, reference and oracle) trips these checks.
- **Infrastructure failures are not scored:** if a degraded or reference measurement is incomplete (any of the three runs failing or producing a non-finite number), or L_D ≤ L_R, the verifier writes no reward and exits non-zero, so Harbor records a verifier error instead of a 0. Failures of the agent's own version remain benchmark outcomes and score 0.
- **Oracle:** replaces the workspace with upstream's `strong-base` reference, so L_O should equal L_R up to measurement noise.
- **Splits:** `full` (18 tasks) and `parity` (the 6-task parity subset).

## Generated Task Structure

```
datasets/microperf/
├── microperf-hotel-c2/
│   ├── task.toml
│   ├── instruction.md
│   ├── environment/
│   │   ├── Dockerfile
│   │   ├── docker-compose.yaml      # privileged main, dockerd at boot
│   │   ├── start-dockerd.sh
│   │   └── system/                  # injected instance -> /workspace/system
│   ├── solution/
│   │   ├── solve.sh                 # oracle: copy the reference into the workspace
│   │   └── reference/               # upstream strong-base system
│   └── tests/
│       ├── test.sh                  # measures degraded, reference, agent (3 runs each)
│       ├── runners.sh               # run_hotel / run_martian, ported from upstream
│       ├── compose_guard.py
│       ├── score.py                 # writes reward.txt and metrics.json
│       ├── task.env                 # SYSTEM, VARIANT, RUNNER, UPSTREAM_COMMIT
│       ├── degraded/                # pristine injected copy (L_D, clean load scripts)
│       └── reference/               # strong-base copy (L_R)
└── ...
```

The adapter code directory:

```
src/microperf/
├── README.md
├── adapter_metadata.json
├── parity_experiment.json
├── pyproject.toml
├── run_microperf.yaml               # oracle / full-dataset job config
├── run_microperf_parity.yaml        # parity job config
└── src/microperf/
    ├── adapter.py
    ├── main.py
    └── task-template/
```

## Run Evaluation / Harness

The tasks need a Docker host that allows privileged containers. On a host whose Docker cannot set container CPU and memory limits, add `--cpus ignore --memory ignore` to the commands below.

### Running with Datasets Registry

After the dataset is registered:

```bash
# Oracle on all 18 tasks
harbor run -d microperf/microperf

# An agent and model of your choice
harbor run -d microperf/microperf -a <agent> -m "<model>"
```

### Using Job Configurations

```bash
# Oracle on locally generated tasks (one trial at a time)
harbor run -c src/microperf/run_microperf.yaml

# The parity configuration (Claude Code 2.1.346, 6 tasks, 3 runs)
harbor run -c src/microperf/run_microperf_parity.yaml
```

Run trials one at a time (`n_concurrent_trials: 1`, as in both configs): the score is a latency measurement, and concurrent trials on the same host distort it.

### Running Individual Trials

```bash
harbor trial start -p datasets/microperf/microperf-hotel-c2 -a oracle
harbor trial start -p datasets/microperf/microperf-hotel-c2 -a <agent> -m "<model>"
```

Each trial writes `verifier/metrics.json` with every measured run (latency, throughput, errors, status) and the reason for the score.

## Usage: Create Task Directories

```bash
cd src/microperf
uv sync

# All 18 tasks (clones upstream at the pinned commit)
uv run microperf --output-dir ../../datasets/microperf

# The 6-task parity subset
uv run microperf --output-dir ../../datasets/microperf-parity --split parity

# Use an existing checkout, one system, or specific tasks
uv run microperf --microperf-root /path/to/microperf --output-dir ../../datasets/microperf --overwrite
uv run microperf --systems hotel --output-dir ../../datasets/microperf
uv run microperf --task-ids microperf-hotel-c2 microperf-martian-nh --output-dir ../../datasets/microperf
```

Flags:
- `--output-dir`: where to write the task directories.
- `--microperf-root`: an existing upstream checkout (default: clone the pinned commit). A checkout at another commit prints a warning.
- `--split`: `full` (default) or `parity`.
- `--systems`: restrict to `hotel` and/or `martian-bank-demo`.
- `--task-ids`: task ids (`microperf-hotel-c2`) or upstream variant names (`hotelreservation-c2`).
- `--limit`: generate at most N tasks.
- `--overwrite`: replace existing task directories.

## Comparison with Original Benchmark (Parity)

Upstream ships the prompt and the measurement scripts but no agent runner, so the original side uses a small runner added in a fork ([yc8272/microperf, branch `harbor-parity`](https://github.com/yc8272/microperf/tree/harbor-parity), Scenario 2 of the adapter guide). It runs the same agent CLI, invoked as Harbor's agent of the same name invokes it, on upstream's prompt, in a container that sees only the workspace, then measures with upstream's `scripts/benchmark.sh` and scores with the paper's formula.

| Agent | Model | Metric | Runs | Dataset Size | Original (mean ± SEM) | Harbor (mean ± SEM) |
|-------|-------|--------|------|--------------|-----------------------|---------------------|
| claude-code@2.1.346 | deepseek-v4-1-flash-261214 | mean reward | 3 | 6 (33% of 18) | 0.8813 ± 0.0575 | 0.7897 ± 0.0881 |

Per-run means (6 tasks each): original 0.7746, 0.9716, 0.8977; Harbor 0.7512, 0.9578, 0.6601. The run ranges overlap (0.7746–0.9716 and 0.6601–0.9578), which meets the guide's matching criterion.

Per-task means over the 3 runs:

| Task | Original | Harbor |
|------|---------:|-------:|
| hotel-c2 | 0.9072 | 0.6667 |
| hotel-c2s | 0.9852 | 0.7075 |
| hotel-n | 0.9312 | 0.6915 |
| hotel-s | 0.9660 | 0.8979 |
| martian-c2 | 0.9587 | 1.0000 |
| martian-nh | 0.5394 | 0.7747 |

Most of the gap comes from round 3 on Harbor: hotel-c2 scored 0 because the agent's Go change did not compile (a variable redeclared in `services/reservation/server.go`), and hotel-n scored 0.156 after a smaller optimization. The original side's one zero is martian-nh in round 1, where the agent's version failed 59.95% of requests (error-rate gate). No agent on either side modified the load generator, and the hotel baselines measured in each round did not drift in one direction (see Notes & Caveats for the noise on this host).

**Setup:**
- Model called as `deepseek-v4.1-flash` through the parity API; it resolved to `deepseek-v4-1-flash-261214` before the run and after every round.
- Both sides ran on the same x86-64 host (8 vCPU, 32 GiB), one trial at a time, interleaved per task: Harbor first in rounds 1 and 3, the original first in round 2. 36 trials in 19 h 44 min (2026-12-19/20).
- No infrastructure retries or regrades were needed on either side. Mean agent time per trial: 10.1 min (Harbor), 10.3 min (original).
- Parity subset: four hotel and two martian variants with different injected anti-patterns (`microperf-hotel-c2`, `-hotel-c2s`, `-hotel-n`, `-hotel-s`, `-martian-c2`, `-martian-nh`), a third of the adapted tasks, chosen to cover both systems while keeping the run at about one day on one host.

**Oracle and no-op on all 18 tasks** (adapter `3c7f39a`, same host): oracle mean 0.9497 (hotel 0.9321, martian 0.9718), 18/18 scored, no verifier errors; nop (no changes) mean 0.0261. The oracle falls short of 1 and the nop exceeds 0 only through measurement noise; see Notes & Caveats.

### Reproduction

Harbor side:

```bash
# 1. Generate the parity subset
cd src/microperf && uv sync
uv run microperf --output-dir ../../datasets/microperf-parity --split parity --overwrite
cd ../..

# 2. Run (ANTHROPIC_API_KEY and ANTHROPIC_BASE_URL set for the parity API)
harbor run -c src/microperf/run_microperf_parity.yaml --cpus ignore --memory ignore

# Single trial, as used for the interleaved run
harbor trial start -p datasets/microperf-parity/microperf-hotel-c2 -a claude-code \
  -m anthropic/deepseek-v4.1-flash --agent-kwarg version=2.1.346 --cpus ignore --memory ignore

# Oracle and nop on all 18 tasks
harbor run -c src/microperf/run_microperf.yaml --cpus ignore --memory ignore
harbor run -c src/microperf/run_microperf.yaml -a nop --cpus ignore --memory ignore
```

Original side (x86-64 Linux with Docker, privileged containers and `lua-socket`):

```bash
git clone -b harbor-parity https://github.com/yc8272/microperf.git && cd microperf

# Agent runs (ANTHROPIC_API_KEY and ANTHROPIC_BASE_URL set)
harbor_parity/run_parity.sh --agent claude-code --agent-version 2.1.346 --model deepseek-v4.1-flash \
  --runs 3 --out results/parity hotel-c2 hotel-c2s hotel-n hotel-s martian-c2 martian-nh

# Baselines without an agent (L_D, L_R and a no-op score)
harbor_parity/run_parity.sh --agent nop --runs 1 --out results/nop \
  hotel-c2 hotel-c2s hotel-n hotel-s martian-c2 martian-nh
```

`run_parity.sh` writes `summary.tsv` with one line per trial. If a baseline measurement fails it keeps the agent's work and measures again (`--measure-attempts`, default 2).

**Links:**
- Original benchmark: https://github.com/zyzcjnb/microperf
- Original-side parity fork: https://github.com/yc8272/microperf/tree/harbor-parity
- Adapter PR: https://github.com/harbor-index/adapters/pull/115
- Dataset PR (harbor-datasets): pending
- Parity experiments (Hugging Face): pending

## Notes & Caveats

**Upstream issues fixed by the adapter (and in the parity fork):**
- wrk2's workload scripts `require("socket")`, but luasocket is not installed upstream; wrk2 then silently benchmarks `GET /` instead of the workload. The image installs `lua-socket`, and any Lua error in wrk2's output fails the measurement.
- Upstream parses wrk2's latency with `sed 's/.*Mean = *//'`, which never matches wrk2's padded `#[Mean    =  …]` line and yields NA. The parser accepts any whitespace.
- martian-bank-demo's `.gitignore` excludes `*.env`, so the stack's service `.env` files and `performance_locust/target_profiles.env` were never committed and the stack cannot start. The adapter writes them with values taken from upstream's own code.
- Several hotel services build the same image tag in parallel, which can race; `docker compose build` is retried once.

**Deviations from upstream's measurement, and why:**
- Upstream measures with the agent-edited tree, including its load scripts; the adapter always uses the pristine load generator, checks compose files (`compose_guard.py`), names compose files with `-f`, and rejects symlinks leaving the workspace. These close ways an agent could change what is measured. They do not affect a system that only changes code, architecture or topology.
- Upstream counts only wrk2's `Non-2xx or 3xx responses` as errors. The paper counts timed-out requests as errors; the adapter counts all wrk2 socket errors (connect, read, write, timeout) as errors and as requests. The parity fork does the same.
- Baselines are measured in every trial on the same host, rather than reused from the paper, because absolute latencies depend on the hardware.
- An incomplete baseline measurement is a verifier error (no reward), not a 0; upstream has no such distinction.

**Not reproduced from the paper:**
- The functional API test suites and data-consistency checks are not in the public release, so only the build/run and error-rate gates are enforced.
- The fairness audit is manual upstream and is not automated here; the instruction's rules (no resource or configuration tuning, no disabling of safeguards) are stated to the agent but not checked.

**Measurement noise on the parity host:**
- Hotel load tests ask wrk2 for a fixed 5,000 req/s. On the 8-vCPU parity host the reference systems reached about 2,200–3,600 req/s during the final runs (about 4,900 on 2026-12-17, on the same host), so requests queue: L_R is 10–18 s instead of tens of milliseconds, and repeated measurements of the same code differ by several seconds. The paper reports far lower absolute latencies on its 2× Xeon 8562Y+ server (for hotel-c2s, L_D 42.07 ms and L_R 3.78 ms in its Table 5, against about 30 s and 13 s here).
- CPU steal on the host was 1.5–7.9% during the final runs, against 0.4% earlier.
- Martian's L_D − L_R gap is only 25–125 ms, so a few milliseconds of noise move a score by 10–20 points.
- The score is capped at 1, so noise can only pull the oracle down and the nop up. This explains the oracle mean of 0.9497 (an earlier oracle run on a quieter day scored 0.995) and the nop mean of 0.0261. Both parity sides saw the same conditions: their L_D values agree within about ±3% on five of the six parity tasks.
- Each trial measures the agent's version last, after the two baselines.

**Scope and known limitations:**
- Systems not adapted yet: media, robot-shop, pitstop, social and spring-petclinic-micro (47 instances). Their runners exist upstream but are not ported.
- Upstream compose files use unpinned images (for example `hashicorp/consul:latest`, `jaegertracing/all-in-one:latest`, `memcached:latest`, and `mongo` without a tag in martian-bank-demo), so results can change when those images are updated.
- Each trial needs about 2.5 GiB of RAM and up to about 30 GiB of disk for the nested Docker images (40 GB is requested), and takes about 25 minutes of verification plus the agent's time.
- Daytona cannot run these tasks: its sandboxes allow at most 4 CPUs, and the tasks request 8.
- One upstream source file in the agent's workspace (`hotelReservation/tracing/mux.go`) carries a copyright line naming `microperf-benchmark`; it is upstream content and is kept unchanged.

## Installation / Prerequisites

- x86-64 Linux host with Docker that allows privileged containers (the prebuilt wrk2 binary is x86-64); Docker Compose v2.
- At least 8 vCPUs and 16 GB of RAM, and about 40 GB of free disk per concurrent trial.
- Network access to pull base images from Docker Hub.
- [uv](https://docs.astral.sh/uv/) and the Harbor CLI (`uv tool install harbor`; the results above used Harbor 0.28.0).
- For the original-side parity runner: `python3` and `lua-socket` (`apt-get install lua-socket`) on the host.

## Troubleshooting

- **`unable to apply cgroup configuration` when a container starts:** the host's Docker cannot set CPU and memory limits. Add `--cpus ignore --memory ignore`.
- **The inner Docker daemon does not start:** the container is not privileged, or `/var/lib/docker` is not a volume. Check `/var/log/start-dockerd.log` and `/var/log/dockerd.log` in the container.
- **`toomanyrequests` / HTTP 429 while pulling images:** Docker Hub's anonymous pull limit. Wait, or log the host in to Docker Hub; each trial pulls the stack's images afresh.
- **A trial ends with a verifier error and no reward:** a degraded or reference measurement failed (see `verifier/metrics.json`, `reason`). Regrade it without rerunning the agent: `harbor trial regrade <trial_dir> -p <task_dir>`.
- **Status values in `verifier/metrics.json`:** `BUILD_ERROR`, `UP_ERROR`, `SEED_ERROR` and `TEST_ERROR` mark failed builds, start-ups, seeding (martian) and load tests; `COMPOSE_REJECTED` and `SYMLINK_ESCAPE` mark an agent version rejected by the integrity checks.
- **Disk full during a trial:** the nested image store needs up to about 30 GiB per trial; free space with `docker system prune` between jobs.

## Citation

```bibtex
@misc{zhang2026benchmarkingcodingagentssystemlevel,
      title={Benchmarking Coding Agents for System-Level Performance Optimization},
      author={Yanze Zhang and Maggie Yongqi Guan and Shudong Liu and Qi Hao and Kanye Ye Wang and Meng Qu and Xiaobo Zhou},
      year={2026},
      eprint={2610.29695},
      archivePrefix={arXiv},
      primaryClass={cs.SE},
      url={https://arxiv.org/abs/2610.29695},
}
```

## Authors & Contributions

This adapter was developed and is maintained by Yingxi Chen (yingxi.chen@outlook.com) as part of Harbor Index 2.0.

MicroPerf-Bench was created by Yanze Zhang, Maggie Yongqi Guan, Shudong Liu, Qi Hao, Kanye Ye Wang, Meng Qu and Xiaobo Zhou; all benchmark systems, injected instances, prompts and measurement scripts are theirs.

**Issues and contributions:** please open issues or pull requests in [harbor-index/adapters](https://github.com/harbor-index/adapters).
