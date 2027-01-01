# Commands for Every Evaluated System

The README gives one command per harness. This page keeps the exact command of each system, with its CLI version and flags.

The exact command for each evaluated system. Key files go in `keys/`.

| Harness | Model | CLI version | Auth | Endpoint |
|---|---|---|---|---|
| codex | `gpt-6.2-astra`, `gpt-6-astra`, `gpt-6.2-sol` | 0.154.0 | `CODEX_AUTH_JSON_PATH` or `OPENAI_API_KEY` | openai.com |
| claude-code | `claude-opus-5-5` (Opus 5.5) | 2.1.281 | subscription OAuth token | anthropic.com |
| claude-code | `claude-fable-5-2` (Fable 5.2), `claude-fable-5-1` (Fable 5.1) | 2.1.281 | subscription OAuth token | anthropic.com |
| claude-code | `glm-5.4` (GLM-5.4), `glm-5.3[1m]` (GLM-5.3) | 2.1.281 | `ANTHROPIC_AUTH_TOKEN` | api.z.ai |
| claude-code | Doubao-Seed-Evolving (Volcano Ark endpoint) | 2.1.281 | `ANTHROPIC_AUTH_TOKEN` | volces.com |
| claude-code | `deepseek-flash[1m]` (DeepSeek V4.1 Flash) | 2.1.281 | `ANTHROPIC_AUTH_TOKEN` | api.deepseek.com |
| claude-code | `hy4-preview` (Hunyuan) | 2.1.281 | Bearer token | hunyuan.tencent.com |
| claude-code | `moonshotai/kimi-k3.1-pro[1m]` (Kimi K3.1 Pro) | 2.1.281 | `ANTHROPIC_AUTH_TOKEN` | api.novita.ai |
| antigravity-cli | `gemini/gemini-4-carbon` (Gemini 4 Carbon) | agy 1.5.20 | `GEMINI_API_KEY` | generativelanguage.googleapis.com |
| grok-build | `grok-4.7` | 1.0.41 | subscription OAuth | x.ai |
| musecode | `muse-wonder-full-1.0` (Muse) | 1.4.13-R6996.1 | subscription login | meta.ai |

<details>
<summary><b>codex + GPT-6.2 Astra, GPT-6 Astra, GPT-6.2 Sol</b></summary>

The command is for `gpt-6-astra`. For the other two models, pass `-m gpt-6.2-astra` or `-m gpt-6.2-sol`.

```bash
export CODEX_AUTH_JSON_PATH=$HOME/.codex/auth.json   # after `codex login`; or export OPENAI_API_KEY=sk-...

env -u OPENAI_API_KEY -u OPENAI_BASE_URL -u ANTHROPIC_API_KEY -u ANTHROPIC_BASE_URL \
harbor run -p tasks/<task> -a codex -m gpt-6-astra -y -n 1 \
  -o jobs --job-name "<task>-astra-max-$(date +%m%d-%H%M)" \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --ak web_search=disabled \
  --ak version=0.154.0 \
  --ak reasoning_effort=max \
  --allow-agent-host "*.openai.com"  --allow-agent-host openai.com \
  --allow-agent-host "*.chatgpt.com" --allow-agent-host chatgpt.com
```

</details>

### claude-code models

Set these once, in place of step 4 of the Quick Start in the [README](../README.md):

```bash
export ARB_PROGRAM=$PWD/infra/prompts/autoresearch.md
export ARB_BUDGET_PY=$PWD/infra/prompts/budget_cc.py
export ARB_BUDGET_HOOK=$PWD/infra/prompts/cc_budget_hook.py
export ARB_AGENT_TIMEOUT_SEC=43200      # 12h, matching [agent] timeout_sec in the task
export ARB_OUTPUT_TOKEN_LIMIT=500000
export CLAUDE_CONFIG_DIR=$(mktemp -d)   # empty, so harbor never picks up the host's own Claude login
```

<details>
<summary><b>claude-code + Opus 5.5</b></summary>

```bash
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL
export CLAUDE_CODE_OAUTH_TOKEN=$(cat keys/opus.key)
M=claude-opus-5-5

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
  --agent-setup-timeout-multiplier 12 --environment-build-timeout-multiplier 3 \
  --allow-agent-host api.anthropic.com --allow-agent-host "*.anthropic.com" \
  --allow-agent-host claude.ai --allow-agent-host "*.claude.ai" \
  --allow-agent-host "*.claude.com" --allow-agent-host platform.claude.com
```

</details>

<details>
<summary><b>claude-code + Fable 5.2, Fable 5.1</b></summary>

The command is for Fable 5.1. For Fable 5.2, set `M=claude-fable-5-2`.

```bash
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL
export CLAUDE_CODE_OAUTH_TOKEN=$(cat keys/fable.key)
M=claude-fable-5-1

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
  --agent-setup-timeout-multiplier 4 --environment-build-timeout-multiplier 3 \
  --allow-agent-host api.anthropic.com --allow-agent-host "*.anthropic.com" \
  --allow-agent-host claude.ai --allow-agent-host "*.claude.ai" \
  --allow-agent-host "*.claude.com" --allow-agent-host platform.claude.com
```

</details>

<details>
<summary><b>claude-code + GLM-5.4, GLM-5.3</b></summary>

The command is for GLM-5.3. For GLM-5.4, pass `-m glm-5.4`.

```bash
unset ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://api.z.ai/api/anthropic
export ANTHROPIC_AUTH_TOKEN=$(cat keys/glm.key)
M='glm-5.3[1m]'

harbor run -p tasks/<task> -a claude-code -m "$M" -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --ak config=$PWD/infra/prompts/cc-settings.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=max \
  --ak version=2.1.281 \
  --ae ANTHROPIC_BASE_URL=https://api.z.ai/api/anthropic \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --agent-setup-timeout-multiplier 12 --environment-build-timeout-multiplier 3 \
  --allow-agent-host api.z.ai
```

</details>

<details>
<summary><b>claude-code + Doubao-Seed-Evolving</b></summary>

```bash
unset ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://ark.cn-beijing.volces.com/api/compatible
export ANTHROPIC_AUTH_TOKEN=$(cat keys/seed.key)
M=<your Ark inference endpoint ID>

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
  --ae ANTHROPIC_BASE_URL=https://ark.cn-beijing.volces.com/api/compatible \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --agent-setup-timeout-multiplier 4 \
  --allow-agent-host ark.cn-beijing.volces.com
```

</details>

<details>
<summary><b>claude-code + DeepSeek V4.1 Flash</b></summary>

```bash
unset OPENAI_BASE_URL OPENAI_API_KEY ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic
export ANTHROPIC_AUTH_TOKEN=$(cat keys/deepseek.key)
M='deepseek-flash[1m]'; S=deepseek-flash      # the small-model aliases take no [1m]

harbor run -p tasks/<task> -a claude-code -m "$M" -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --ak config=$PWD/infra/prompts/cc-settings.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=max \
  --ak version=2.1.281 \
  --ae "ANTHROPIC_MODEL=$M" --ae "ANTHROPIC_DEFAULT_OPUS_MODEL=$M" --ae "ANTHROPIC_DEFAULT_SONNET_MODEL=$M" \
  --ae ANTHROPIC_DEFAULT_HAIKU_MODEL=$S --ae ANTHROPIC_SMALL_FAST_MODEL=$S --ae CLAUDE_CODE_SUBAGENT_MODEL=$S \
  --ae ANTHROPIC_BASE_URL=https://api.deepseek.com/anthropic \
  --ae CLAUDE_CODE_AUTO_COMPACT_WINDOW=786432 \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --agent-setup-timeout-multiplier 4 \
  --allow-agent-host api.deepseek.com
```

</details>

<details>
<summary><b>claude-code + Hunyuan hy4-preview</b></summary>

```bash
unset ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://eval.hunyuan.tencent.com/openapi/v2/data
export ARB_HUNYUAN_BEARER=$(cat keys/hunyuan.key)        # handed to the container by hunyuan.yaml
export ARB_HY_READ_GUARD=$PWD/infra/prompts/hy_read_guard.py
M=hy4-preview

harbor run -p tasks/<task> -a claude-code -m $M -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --extra-docker-compose $PWD/infra/prompts/hunyuan.yaml \
  --ak config=$PWD/infra/prompts/cc-settings-hunyuan.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=high \
  --ak version=2.1.281 \
  --ae ANTHROPIC_MODEL=$M --ae ANTHROPIC_DEFAULT_OPUS_MODEL=$M --ae ANTHROPIC_DEFAULT_SONNET_MODEL=$M \
  --ae ANTHROPIC_DEFAULT_HAIKU_MODEL=$M --ae ANTHROPIC_SMALL_FAST_MODEL=$M --ae CLAUDE_CODE_SUBAGENT_MODEL=$M \
  --ae ANTHROPIC_BASE_URL=https://eval.hunyuan.tencent.com/openapi/v2/data \
  --ae CLAUDE_CODE_EFFORT_LEVEL=high --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --agent-setup-timeout-multiplier 4 \
  --allow-agent-host eval.hunyuan.tencent.com
```

</details>

<details>
<summary><b>claude-code + Kimi K3.1 Pro</b></summary>

```bash
unset ANTHROPIC_API_KEY CLAUDE_CODE_OAUTH_TOKEN
export ANTHROPIC_BASE_URL=https://api.novita.ai/anthropic
export ANTHROPIC_AUTH_TOKEN=$(cat keys/kimi.key)
M='moonshotai/kimi-k3.1-pro[1m]'; S=moonshotai/kimi-k3.1-pro

harbor run -p tasks/<task> -a claude-code -m "$M" -y -n 1 -r 0 \
  --ak prompt_template_path=$PWD/infra/prompts/autoresearch.j2 \
  --extra-docker-compose $PWD/infra/prompts/mount.yaml \
  --extra-docker-compose $PWD/infra/prompts/cc-budget-hook.yaml \
  --ak config=$PWD/infra/prompts/cc-settings.json \
  --ak disallowed_tools="WebSearch,WebFetch" \
  --ak reasoning_effort=max \
  --ak version=2.1.281 \
  --ae "ANTHROPIC_MODEL=$M" --ae "ANTHROPIC_DEFAULT_OPUS_MODEL=$M" --ae "ANTHROPIC_DEFAULT_SONNET_MODEL=$M" \
  --ae ANTHROPIC_DEFAULT_HAIKU_MODEL=$S --ae ANTHROPIC_SMALL_FAST_MODEL=$S --ae CLAUDE_CODE_SUBAGENT_MODEL=$S \
  --ae ANTHROPIC_BASE_URL=https://api.novita.ai/anthropic \
  --ae CLAUDE_CODE_AUTO_COMPACT_WINDOW=786432 \
  --ae CLAUDE_CODE_MAX_OUTPUT_TOKENS=128000 --ae MAX_THINKING_TOKENS=127999 \
  --ae CLAUDE_CODE_EFFORT_LEVEL=max --ae DISABLE_AUTOUPDATER=1 --ae CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1 \
  --agent-setup-timeout-multiplier 12 \
  --allow-agent-host api.novita.ai
```

</details>

### Other harnesses

<details>
<summary><b>antigravity-cli + Gemini 4 Carbon</b></summary>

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
  --agent-setup-timeout-multiplier 3 \
  --allow-agent-host generativelanguage.googleapis.com
```

</details>

<details>
<summary><b>grok-build + grok-4.7</b></summary>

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
<summary><b>musecode + Muse Wonder Full</b></summary>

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
  --allow-agent-host api.meta.ai --allow-agent-host auth.meta.com \
  --agent-timeout-multiplier 1 --agent-setup-timeout-multiplier 12 --environment-build-timeout-multiplier 3
```

</details>

Every public task except `locomo_longterm_memory` runs `no-network` in both the agent and the verifier
phase. For those tasks the `--allow-agent-host` lines above are the only opening, and they are supplied
at run time, so no endpoint is baked into the task. `locomo_longterm_memory` calls a model itself, so its
`task.toml` also allows OpenAI and Azure hosts in both phases. Full specification:
[`docs/network-policy.md`](network-policy.md).
