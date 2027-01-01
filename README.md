<p align="center">
  <img src="assets/logo.jpg" width="330" alt="RSI-Exam">
</p>

<h3 align="center">RSI-Exam 1.0: Benchmarking Recursive Self-Improvement through Executable Research</h3>

<p align="center">
  Can frontier AI agents recursively improve their own research methods, and do the gains generalize to unseen inputs?
</p>

<p align="center">
  <a href="https://rsi-exam.ai"><img src="https://img.shields.io/badge/Website-rsi--exam.ai-2c5f5d" alt="Website"></a>
  <a href="https://arxiv.org/abs/2612.12838"><img src="https://img.shields.io/badge/arXiv-2612.12838-b31b1b" alt="arXiv"></a>
  <a href="https://huggingface.co/datasets/RSI-Exam/RSI-Exam-1.0"><img src="https://img.shields.io/badge/%F0%9F%A4%97%20HuggingFace-RSI--Exam--1.0-ffcc4d" alt="HuggingFace"></a>
  <a href="https://discord.gg/EfZHARpT7Z"><img src="https://img.shields.io/badge/Discord-join-5865F2?logo=discord&logoColor=white" alt="Discord"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-yellow.svg" alt="MIT License"></a>
  <a href="docs/wechat.md"><img src="https://img.shields.io/badge/WeChat-group-07C160?logo=wechat&logoColor=white" alt="WeChat"></a>
</p>

---

<p align="center">
  <img src="assets/teaser.png" width="900" alt="Overview of RSI-Exam 1.0: 80 research tasks in six domains">
</p>

**RSI-Exam 1.0** is a benchmark of **80 research tasks in six domains**, contributed by more than
130 domain experts from 50 institutions. In each task, an agent has up to 12 hours to improve a
working method with a self-check on visible inputs. A separate verifier then executes the
submitted method once on hidden inputs, so the score measures whether the improvement generalizes.

This repository holds the **evaluation infrastructure**. The **35 public tasks** are on
[🤗 RSI-Exam/RSI-Exam-1.0](https://huggingface.co/datasets/RSI-Exam/RSI-Exam-1.0), and the other
45 tasks are kept private. To be evaluated on all 80 tasks, write to
[contact@rsi-exam.ai](mailto:contact@rsi-exam.ai).

## 🔥 News

- **2026-12-08** — **RSI-Exam 1.0** is released together with the
  [paper](https://arxiv.org/abs/2612.12838): 80 tasks in six domains,
  19 model–harness systems, and 1,520 rollouts. The tasks of version 0.1 were reviewed again,
  revised or removed, and new tasks were added.
- **2026-08-29** — The call for contributors opens: domain experts can write a task from their own
  field, review a task, or audit a rollout. The details and the forms are at
  [rsi-exam.ai/contribute.html](https://rsi-exam.ai/contribute.html).
- **2026-08-28** — **RSI-Exam 0.1** data and code are released: the 35 public tasks of the 88-task
  version on [🤗 RSI-Exam/RSI-Exam-0.1](https://huggingface.co/datasets/RSI-Exam/RSI-Exam-0.1), and the
  evaluation infrastructure in this repository. The README of version 0.1 is archived at
  [`docs/v0.1/README.md`](docs/v0.1/README.md).
- **2026-08-26** — The website [rsi-exam.ai](https://rsi-exam.ai) goes live with the 88-task
  leaderboard of version 0.1 (Full / Public 35 / Private 53), per-domain task pages, and the
  evaluation pipeline.

## 🤔 What Is RSI-Exam

To improve itself, a system must first be able to improve a method that it has developed. RSI-Exam
measures this core component capability of recursive self-improvement, with the evaluated model and
harness held fixed.

<p align="center">
  <img src="assets/evaluation.png" width="900" alt="The three stages of an evaluation: inherit, improve, verify">
</p>

An evaluation of a system on a task, which we call a rollout, has three stages.

1. **Inherit.** The agent receives the task instruction, a working method (the starter), visible
   data, and a research protocol shared by all tasks.
2. **Improve.** For up to 12 hours, the agent proposes a change, edits the method, runs it, checks
   the result on the visible data, and saves the version. Each round starts from a version that
   the agent produced earlier.
3. **Verify.** A verifier executes the submitted method once on hidden data in a fresh container.
   The score is never returned to the agent.

Scores are reported on a common scale: the starter scores **0**, a reference solution scores
**60**, and a justified ceiling scores **100**. The anchors of a task are fixed when the benchmark
is released.

### Tasks

<p align="center">
  <img src="assets/taskbank.png" width="900" alt="The task bank of RSI-Exam 1.0, grouped by domain">
</p>

Every task is a problem that a domain expert takes from their own research, and it passes four
stages of review before it is admitted: review of the proposal, automated checks of the task
package, tests of the verifier with submissions that attempt to cheat, and an audit of the
rollouts of all evaluated systems.

## 🏆 Leaderboard

Mean normalized score on hidden inputs. The full results, including per-domain scores and
per-task trajectories, are at [rsi-exam.ai](https://rsi-exam.ai).

<p align="center">
  <img src="assets/leaderboard.png" width="760" alt="Overall leaderboard of 19 systems and their scores in each of the six domains">
</p>

Score against the average resources that a system uses on one task:

<p align="center">
  <img src="assets/resources.png" width="820" alt="Mean score against output tokens, agent steps, run time and cost per task">
</p>

## 🚀 Quick Start

**1. Install Harbor**

```bash
uv tool install harbor
```

**2. Get the public tasks**

```bash
hf download RSI-Exam/RSI-Exam-1.0 --repo-type dataset --local-dir .
```

This creates `tasks/<task>/` for each of the 35 public tasks.

**3. Set the task-side API key, if you run the task that needs one**

One public task calls a model from inside the task. Copy
[`.env.local.example`](.env.local.example) to `.env.local` and fill it in.

| Task | Key | What the model does there |
|---|---|---|
| `locomo_longterm_memory` | `MEMORY_LLM_API_KEY` | the frozen base model of the memory system that the agent improves |

```bash
set -a; source .env.local; set +a
```

**4. Set the run-wide variables**

```bash
export ARB_PROGRAM=$PWD/infra/prompts/autoresearch.md
export ARB_BUDGET_PY=$PWD/infra/prompts/budget.py
export ARB_AGENT_TIMEOUT_SEC=43200      # 12 hours, matching [agent] timeout_sec in the task
export ARB_OUTPUT_TOKEN_LIMIT=500000
```

**5. Run a task and view the result**

```bash
harbor run -p tasks/<task> ...     # the command of your system from Harnesses & Models
harbor view jobs                   # point at jobs/, not at one job directory
```

## 🧩 What the Agent Is Given

Besides the task itself, two files are mounted into the agent's container.

**The instruction** — [`autoresearch.j2`](infra/prompts/autoresearch.j2). Keep improving an
inherited weak baseline: form a hypothesis, build it, measure it, log the version, repeat. And keep
in mind that the score you can see is only a proxy — the real grader is the sealed split you never
see. harbor renders it per task, together with the task's own `instruction.md`.

**The reminder** — [`budget.py`](infra/prompts/budget.py). Called by the task's own self-check, so
a budget line rides along with every measurement the agent takes. In the last 10% of the window it
turns into a wrap-up notice.

Both are mounted by [`mount.yaml`](infra/prompts/mount.yaml); pass the template through
`--ak prompt_template_path=` and the overlay through `--extra-docker-compose`.

## 🤖 Harnesses & Models

One command per harness is given below, and the exact command of every evaluated system is in
[`docs/commands.md`](docs/commands.md). The commands read credentials from files in `keys/`, a
folder that you create yourself and that git ignores.

<details>
<summary><b>codex</b> (GPT-6.2 Astra, GPT-6 Astra, GPT-6.2 Sol)</summary>

```bash
export CODEX_AUTH_JSON_PATH=$HOME/.codex/auth.json   # after `codex login`; or export OPENAI_API_KEY=sk-...
M=gpt-6.2-astra                                      # or gpt-6-astra, gpt-6.2-sol

env -u OPENAI_API_KEY -u OPENAI_BASE_URL -u ANTHROPIC_API_KEY -u ANTHROPIC_BASE_URL \
harbor run -p tasks/<task> -a codex -m $M -y -n 1 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --ak web_search=disabled \
  --ak version=0.154.0 \
  --ak reasoning_effort=max \
  --allow-agent-host "*.openai.com"  --allow-agent-host openai.com \
  --allow-agent-host "*.chatgpt.com" --allow-agent-host chatgpt.com
```

</details>

<details>
<summary><b>claude-code</b> with an Anthropic model (Claude Fable 5.2, Claude Opus 5.5, Claude Fable 5.1)</summary>

For every claude-code run, set these once in place of step 4 of the Quick Start:

```bash
export ARB_PROGRAM=$PWD/infra/prompts/autoresearch.md
export ARB_BUDGET_PY=$PWD/infra/prompts/budget_cc.py
export ARB_BUDGET_HOOK=$PWD/infra/prompts/cc_budget_hook.py
export ARB_AGENT_TIMEOUT_SEC=43200      # 12 hours, matching [agent] timeout_sec in the task
export ARB_OUTPUT_TOKEN_LIMIT=500000
export CLAUDE_CONFIG_DIR=$(mktemp -d)   # empty, so Harbor never picks up the Claude login of the host
```

```bash
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL
export CLAUDE_CODE_OAUTH_TOKEN=$(cat keys/claude.key)
M=claude-fable-5-2                      # or claude-opus-5-5, claude-fable-5-1

harbor run -p tasks/<task> -a claude-code -m $M -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --ak config=$PWD/infra/prompts/cc-settings.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=max \
  --ak version=2.1.281 \
  --ae ANTHROPIC_MODEL=$M --ae ANTHROPIC_DEFAULT_OPUS_MODEL=$M --ae ANTHROPIC_DEFAULT_SONNET_MODEL=$M \
  --ae ANTHROPIC_DEFAULT_HAIKU_MODEL=$M --ae ANTHROPIC_SMALL_FAST_MODEL=$M --ae CLAUDE_CODE_SUBAGENT_MODEL=$M \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --allow-agent-host api.anthropic.com --allow-agent-host "*.anthropic.com" \
  --allow-agent-host claude.ai --allow-agent-host "*.claude.ai" \
  --allow-agent-host "*.claude.com" --allow-agent-host platform.claude.com
```

</details>

<details>
<summary><b>claude-code</b> with a model served through an Anthropic-compatible endpoint (GLM, DeepSeek, Kimi, Doubao, Hy4)</summary>

Use the same run-wide variables as above. Set the endpoint and key of the provider, pass its model
ID, and allow only its host. The example is GLM-5.4.

```bash
unset ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://api.z.ai/api/anthropic
export ANTHROPIC_AUTH_TOKEN=$(cat keys/glm.key)
M=glm-5.4

harbor run -p tasks/<task> -a claude-code -m "$M" -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --ak config=$PWD/infra/prompts/cc-settings.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=max \
  --ak version=2.1.281 \
  --ae ANTHROPIC_BASE_URL=$ANTHROPIC_BASE_URL \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --allow-agent-host api.z.ai
```

</details>

<details>
<summary><b>antigravity-cli</b> (Gemini 4 Carbon)</summary>

One-time setup:

1. Put the agy 1.5.20 binary at `bin/agy-1.5.20`:

   ```bash
   chmod 755 bin/agy-1.5.20
   sha256sum bin/agy-1.5.20   # must be f4fd2a6b777d25a19f08a48c6959908fd1fbb3bd63d918d4937ae8f925e59b48
   ```

2. Install harbor 0.27 in its own environment (the global harbor stays untouched):

   ```bash
   uv venv bin/harbor-0.27 --python 3.12
   uv pip install --python bin/harbor-0.27/bin/python harbor==0.27.0
   ```

Run:

```bash
unset GOOGLE_API_KEY GOOGLE_APPLICATION_CREDENTIALS GOOGLE_GENAI_USE_VERTEXAI AGY_ADC_AUTH
export GEMINI_API_KEY=$(cat keys/gemini-carbon.key)
export ARB_BUDGET_PY=$PWD/infra/gemini/budget.py            # replaces budget.py: reads agy usage
export ARB_GEMINI_DIR=$PWD/infra/gemini

bin/harbor-0.27/bin/harbor run -p tasks/<task> -a antigravity-cli -m gemini/gemini-4-carbon -y -n 1 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --ak reasoning_effort=high \
  --ak binary_path=$PWD/bin/agy-1.5.20 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/gemini/agy-native.yaml \
  --allow-agent-host generativelanguage.googleapis.com
```

</details>

<details>
<summary><b>grok-build</b> (Grok 4.7)</summary>

```bash
export XAI_API_KEY=unused-oauth-placeholder    # placeholder; the CLI uses auth.json
export ARB_GROK_AUTH=$PWD/keys/grok-auth.json

harbor run -p tasks/<task> -a grok-build -m grok-4.7 -y -n 1 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/grok-oauth.yaml \
  --ak reasoning_effort=xhigh \
  --ak version=1.0.41 \
  --allow-agent-host api.x.ai \
  --allow-agent-host cli-chat-proxy.grok.com \
  --allow-agent-host auth.x.ai
```

If the log says `Not signed in`, the login in `keys/grok-auth.json` has expired. Get a fresh one.

</details>

<details>
<summary><b>musecode</b> (Muse Wonder Full)</summary>

One-time setup:

1. Download the Muse CLI:

   ```bash
   mkdir -p bin
   curl -fL -o bin/muse-bin-1.4.13-R6996.1 'https://lookaside.facebook.com/lookaside/muse/download/?channel=muse&version=1.4.13-R6996.1&file=muse-x86-linux'
   sha256sum bin/muse-bin-1.4.13-R6996.1   # must be 51e97f8de0aa175080e6576cbc055510a95dfe0ededf175c7f6b34fc8e3bf524
   chmod 755 bin/muse-bin-1.4.13-R6996.1
   ```

2. Install harbor 0.24 in its own environment. The adapter imports `harbor.agents.model_connection`,
   which harbor 0.25 and later no longer include:

   ```bash
   uv venv bin/harbor-0.24 --python 3.12
   uv pip install --python bin/harbor-0.24/bin/python harbor==0.24.0
   ```

Run:

```bash
unset META_API_KEY OPENAI_API_KEY           # META_API_KEY would override the subscription login
export PYTHONPATH=$PWD/infra/muse           # lets harbor find harbor_ext.musecode
export MUSE_AUTH_JSON=$PWD/keys/muse-auth.json
export MUSE_BINARY_HOST_PATH=$PWD/bin/muse-bin-1.4.13-R6996.1
export MUSE_SESSION_ID=rsi-exam-muse-$(date +%Y%m%d%H%M%S)
M=muse-wonder-full-1.0

bin/harbor-0.24/bin/harbor run -p tasks/<task> -a harbor_ext.musecode:MuseCode -m $M -e docker -y -n 1 -k 1 -r 0 \
  --ak reasoning_effort=max --ak contributor_mode=on --ak muse_binary_path=/opt/muse/muse \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/muse/musecode-mount.yaml \
  --allow-agent-host api.meta.ai --allow-agent-host auth.meta.com
```

</details>

Every public task except `locomo_longterm_memory` runs `no-network` in both the agent and the verifier
phase. For those tasks the `--allow-agent-host` lines above are the only opening, and they are supplied
at run time, so no endpoint is baked into the task. `locomo_longterm_memory` calls a model itself, so its
`task.toml` also allows OpenAI and Azure hosts in both phases. Full specification:
[`docs/network-policy.md`](docs/network-policy.md).

## 📊 Running a Batch

Point `-p` at a directory that is not itself a task, and Harbor runs every task under it.

```bash
harbor run -p tasks -a codex -m gpt-6.2-astra -n 8 ...       # every task under tasks/
harbor run -p tasks -i "qec*" -i "bbo*" -n 3 ...             # only these, globs allowed
harbor run -p tasks -x "g1_*" -n 8 ...                       # every task except these
```

`-n` is the number of rollouts that run at the same time, and `-k` repeats each task.

## 📁 Reading Results

```
jobs/<timestamp>/<task>__<id>/
  agent/<harness>.txt          full trajectory of the agent
  agent/trajectory.json        normalized trajectory
  artifacts/app/methods/       what the agent submitted, including versions/
  verifier/reward.json         the hidden-set score divided by 100, plus the native metric of the task
  result.json  trial.log  config.json
```

```bash
harbor view jobs                       # web UI; point at jobs/, not at one job directory
```

## 📝 Citation

```bibtex
@article{ye2026rsiexam,
  title   = {{RSI-Exam} 1.0: Benchmarking Recursive Self-Improvement through Executable Research},
  author  = {Xinyu Ye and Kaiwen Xiong and Haoqin Tu and Siwei Han and Haonian Ji and Junlin Chen and Meng Chen and Jianwen Chen and Shi Qiu and Wenhao Zheng and Zhaoyang Wang and Huichi Zhou and Sicong Jiang and Haoting Zhang and Jiaqi Liu and Xingbo Du and Yanqing Liu and Nuo Yi and Peng Xia and {{\ldots}} and Patrick Diamond and Jianqing Fan and Peter Glynn and Yun Li and Tengyu Ma and Yejin Choi and David Pennock and Jun Wang and Lei Xing and Alan Yuille and James Zou and Chaithanya Bandi and Vincent Sunn Chen and Steven Dillmann and Zhen Dong and Yuyin Zhou and Junchi Yan and Hongyi Wang and Linjun Zhang and Zeyu Zheng and Cihang Xie and Huaxiu Yao},
  journal = {arXiv preprint arXiv:2612.12838},
  year    = {2026}
}
```

## 📄 License

The evaluation infrastructure in this repository is released under the MIT license. See
[LICENSE](LICENSE). Each task states its own data sources and their licenses.

## 📮 Contact

To be evaluated on all 80 tasks, write to [contact@rsi-exam.ai](mailto:contact@rsi-exam.ai).
For questions and contributions, join us on [Discord](https://discord.gg/EfZHARpT7Z) or in the
[WeChat group](docs/wechat.md).
