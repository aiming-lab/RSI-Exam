"""Harbor adapter for Muse Code (`muse`), Meta's terminal coding agent.

muse_wonder1024 variant (2026-10-24), copied from
muse_xhigh_recovery0922/muse-kit/harbor_ext/musecode.py with minimal changes:
  * CLI pinned to 1.4.13-R6996.1 (sha256 51e97f8d..., = official lookaside
    manifest x86_linux checksum).  The RAW binary is bind-mounted at
    /opt/muse/muse and its sha256 is checked in-container before use; the
    bash launcher `bin/muse` (which self-updates) is NOT used.
  * Auth = Muse Code subscription login (auth.json from `muse login`), not
    META_API_KEY.  The host auth.json path comes from MUSE_AUTH_JSON (never
    its content); it is uploaded with docker cp to
    /tmp/.musecode-xdg-config/muse/auth.json (0600, dir 0700) -- deliberately
    NOT under /logs/agent, which is the host-mounted trial log tree -- and
    removed after the run.  META_API_KEY/OPENAI_API_KEY are unset on the muse
    command line because META_API_KEY outranks a stored login.
  * --api-key-stdin and --base-url are no longer passed (auth.json carries
    api_base_url https://api.meta.ai/v1).
  * --contributor-mode is passed explicitly (kwarg ``contributor_mode``,
    default "on" by user decision 2026-10-25: more subscription allowance,
    data may be used by Meta for training).  The 1.4.13 CLI default is OFF.
    Measured on the wire: with ``-m muse-wonder-full-1.0 --contributor-mode
    on`` the main request goes to ``muse-wonder-full-1.0-contributor``
    (effort max, x-tbh-contributor-mode: 1) and reminders to
    ``muse-spark-1.3-contributor`` (effort low).
  * Session-log usage format re-verified on 1.4.13 (same goal_usage_attribution
    / model_completed records).  1.4.13 also prints a ``run.usage`` record on
    the --json stdout (main run only, children_included=false, plus the
    subscription allowance); it is copied into musecode-usage.json as a
    cross-check, never used for the bill.
  * museproxy mode is not supported with subscription auth (raises).

Load it with harbor's unified ``-a`` flag (harbor >= 0.21 re-interprets an
agent name containing ``:`` as an import path; ``--agent-import-path`` is
deprecated/hidden there)::

    export PYTHONPATH=$PWD                       # parent of harbor_ext/
    export META_API_KEY="$(cat ~/harness_creds/meta_llm_key)"   # never in argv
    harbor run -p <task> -a harbor_ext.musecode:MuseCode \
      -m rl-muse-spark-1-3-sglang-playground ...

Design notes (all measured on muse 1.0.3-R2198.1, 2026-09-09; see the report
that ships with this file for the raw numbers):

Secrets
    The key is never placed in any argv.  ``--ae KEY=...`` lands in the harbor
    *host* process argv and ``env=`` on an exec lands in the ``docker compose
    exec -e`` argv, both visible to ``ps``.  Instead the key is uploaded to a
    0600 file inside the container (``environment.upload_file``, i.e. docker
    cp) and fed to ``muse exec --api-key-stdin`` via a shell redirect.

Trajectory / tokens
    THREE candidate sources were compared on the same run:
      * ``muse exec --json`` stdout JSONL -- carries lifecycle + output text but
        **no usage at all** and no tool names/arguments.  Unusable for tokens.
      * ``muse export`` -- rich, but exports only the ROOT session.  Measured
        undercount vs the wire: 36% of input tokens and 78% of output tokens
        missing, because the reminder sub-agents are separate sessions.
      * the on-disk session store, ``$XDG_DATA_HOME/muse/sessions/**`` --
        root ``session.jsonl`` PLUS ``subagent/<uuid>/session.jsonl``.  Summing
        these reproduces the wire total exactly.  <- what this adapter uses.

    Within one session.jsonl every model call is reported TWICE with identical
    numbers, once as ``model_completed`` and once as ``goal_usage_attribution``.
    Naively summing "anything with input_tokens" reads exactly 2x (the same trap
    gemini-cli has).  The billed family here is ``goal_usage_attribution`` with
    ``usage_family == "provider"`` and ``reported is True``, de-duplicated by
    ``usage_id`` (``usage_family == "tool"`` rows are all-zero and excluded);
    ``model_completed`` is summed separately as a cross-check only.

    ``output_tokens`` INCLUDES ``reasoning_tokens`` (verified against the
    provider's own ``response.completed`` usage object: input+output ==
    total_tokens on every request, with reasoning nested under
    ``output_tokens_details``).  Reasoning is therefore reported as an extra
    field, never added on top of completion tokens.  opencode's convention is
    the REVERSE (its output excludes reasoning and must be added), so the two
    adapters must never share a summing routine.

Sub-agents
    Muse spawns hidden "reminder" sub-agents (skill / goal / verify reminders)
    that issue their own ``POST /v1/responses``.  Measured share on a 3-step
    task: 5 of 8 model requests, 36% of input tokens, 78% of output tokens.
    ``--max-model-steps`` bounds only the main agent, so it is not a budget.
    Their reasoning effort is chosen by the runtime (low / minimal / high seen
    across runs) and is not configurable.

Reasoning effort
    ``--reasoning-effort`` defaults to ``high`` and there is no "off"; ``none``
    is a valid level but is still an explicit choice.  Nothing is pinned by
    default here -- the adapter sends no ``--reasoning-effort`` flag unless the
    caller passes ``--ak reasoning_effort=...`` -- so runs use the CLI default
    ``high``.  Record that fact in the run log; it is not neutral, it is just
    the vendor default.

Sandbox / approvals
    ``muse`` defaults to an OS sandbox + interactive approval prompts +
    ``--sandbox-network proxy-only``.  A headless run inside a harbor container
    hangs without ``--approval-mode never --disable-sandbox``.

MUSE_CUSTOM_HEADERS
    Undocumented; ``Name: Value`` pairs separated by NEWLINES (commas do not
    split).  A malformed value is not fatal -- muse prints
    ``MUSE_CUSTOM_HEADERS contains invalid provider header input`` and silently
    drops the header.  That string is asserted absent both at setup time (via a
    network-free ``--provider echo`` run) and after the real run.
"""

from __future__ import annotations

import json
import os
import re
import shlex
from pathlib import Path
from urllib.parse import urlparse
from typing import Any, override

from harbor.agents.installed.base import (
    BaseInstalledAgent,
    CliFlag,
    EnvVar,
    NonZeroAgentExitCodeError,
    with_prompt_template,
)
from harbor.agents.model_connection import ModelConnectionSpec
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext
from harbor.models.trajectories import (
    Agent,
    FinalMetrics,
    Metrics,
    Observation,
    ObservationResult,
    Step,
    ToolCall,
    Trajectory,
)
from harbor.utils.trajectory_utils import format_trajectory_json

# --------------------------------------------------------------------------
# Pinned distribution.  MUSE_CUSTOM_HEADERS and the session-log layout are both
# undocumented, so the version is pinned and self-update is disabled; a silent
# upgrade could move either without warning.
# --------------------------------------------------------------------------
MUSE_VERSION = "1.4.13-R6996.1"
MUSE_SHA256 = "51e97f8de0aa175080e6576cbc055510a95dfe0ededf175c7f6b34fc8e3bf524"
MUSE_DOWNLOAD_HOST = "lookaside.facebook.com"
# Cap on retained malformed-line samples (offset + 120-char head) so a badly
# corrupted log cannot blow up musecode-usage.json.
_MAX_MALFORMED_SAMPLES = 50

# muse reports "workspace root: /app"; that is also where harbor collects the
# task's declared artifacts from.
_WORKSPACE = "/app"

# Byte-compiled leftovers must be gone BEFORE harbor collects artifacts, because
# grading happens before upload: some task graders reject any non-".py" file in
# the submitted method directory and fail the trial with SubmissionError even
# though the agent's work was fine.  The task's own mandatory selfcheck is what
# creates them, so the agent cannot avoid it.  Filtering at upload time is too
# late.  Only __pycache__/*.pyc/*.pyo are touched -- never a .py or any other
# file -- and the .py count is measured before and after as a self-check.
_PYCACHE_CLEANUP = f"""
set -u
ws={_WORKSPACE}
n_dir=$(find "$ws" -type d -name __pycache__ 2>/dev/null | wc -l)
n_pyc=$(find "$ws" -type f \\( -name '*.pyc' -o -name '*.pyo' \\) 2>/dev/null | wc -l)
n_py_before=$(find "$ws" -type f -name '*.py' 2>/dev/null | wc -l)
n_all_before=$(find "$ws" -type f 2>/dev/null | wc -l)
find "$ws" -type d -name __pycache__ -prune -exec rm -rf {{}} + 2>/dev/null || true
find "$ws" -type f \\( -name '*.pyc' -o -name '*.pyo' \\) -delete 2>/dev/null || true
n_dir_after=$(find "$ws" -type d -name __pycache__ 2>/dev/null | wc -l)
n_pyc_after=$(find "$ws" -type f \\( -name '*.pyc' -o -name '*.pyo' \\) 2>/dev/null | wc -l)
n_py_after=$(find "$ws" -type f -name '*.py' 2>/dev/null | wc -l)
n_all_after=$(find "$ws" -type f 2>/dev/null | wc -l)
echo "musecode-pycache-cleanup removed_dirs=$n_dir removed_files=$n_pyc \
remaining_dirs=$n_dir_after remaining_files=$n_pyc_after \
py_before=$n_py_before py_after=$n_py_after \
all_files_before=$n_all_before all_files_after=$n_all_after"
if [ "$n_py_before" != "$n_py_after" ]; then
  echo "musecode-pycache-cleanup ERROR: .py count changed $n_py_before -> $n_py_after" >&2
fi
""".strip()
# Meta's relay. Also the value harbor CANNOT infer: MODEL_CONNECTION has to
# claim provider "openai" to pick up OPENAI_* env fallbacks, and harbor then
# defaults base_url to https://api.openai.com/v1, which is never right for
# `--provider meta`. That inferred value is treated as "unset" below.
MUSE_DEFAULT_BASE_URL = "https://api.meta.ai/v1"
_OPENAI_INFERRED_BASE_URL = "https://api.openai.com/v1"
_MUSE_URL = (
    "https://lookaside.facebook.com/lookaside/muse/download/"
    "?channel=muse&version={version}&file={file}"
)
_ARCH_FILE = {
    "x86_64": "muse-x86-linux",
    "amd64": "muse-x86-linux",
    "aarch64": "muse-aarch64-linux",
    "arm64": "muse-aarch64-linux",
}

# Printed by muse when MUSE_CUSTOM_HEADERS cannot be parsed.  The run still
# succeeds and looks fine, so this must be asserted, not eyeballed.
HEADER_CANARY = "MUSE_CUSTOM_HEADERS contains invalid provider header input"

_CONTAINER_LOGS = "/logs/agent"
_MUSE_LOGS = f"{_CONTAINER_LOGS}/musecode"
_STDOUT_JSONL = f"{_MUSE_LOGS}/musecode.jsonl"
_STDERR_TXT = f"{_MUSE_LOGS}/musecode.stderr.txt"
_SETUP_CANARY_TXT = f"{_MUSE_LOGS}/setup-canary.txt"
# NOT under /logs/agent: that dir is bind-mounted to the host trial log
# tree, so a key written there would survive the run on disk.
_KEY_FILE = "/tmp/.musecode-provider-key"
# In proxy mode the agent container never receives the real key: this
# placeholder is what `muse` sends, and museproxy discards it and injects the
# real bearer from its own container.  Kept non-empty because `muse` refuses to
# start without *a* key on stdin.
_PLACEHOLDER_KEY = "museproxy-placeholder-not-a-credential"
_DEFAULT_PROXY_BASE_URL = "http://127.0.0.1:8790/v1"
# `muse` withholds the Meta bearer from a base_url that is "off the sanctioned
# front door" unless the URL is pinned in settings under endpoint_transport with
# auth="bearer"; the binary says outright that "a settings pin does not vouch
# for a --base-url flag", so in proxy mode the flag is dropped and this file is
# written instead.
_PROMPT_FILE = f"{_MUSE_LOGS}/prompt.txt"
# Subscription credentials live OUTSIDE /logs/agent (host-mounted log tree).
_AUTH_CONFIG_HOME = "/tmp/.musecode-xdg-config"
_AUTH_FILE = f"{_AUTH_CONFIG_HOME}/muse/auth.json"
_XDG = {
    "XDG_CONFIG_HOME": _AUTH_CONFIG_HOME,
    "XDG_DATA_HOME": f"{_MUSE_LOGS}/xdg-data",
    "XDG_STATE_HOME": f"{_MUSE_LOGS}/xdg-state",
    "XDG_CACHE_HOME": f"{_MUSE_LOGS}/xdg-cache",
}
_SETTINGS_FILE = f"{_XDG['XDG_CONFIG_HOME']}/muse/settings.json"
# Host-side mirror of XDG_DATA_HOME (harbor mounts logs_dir at /logs/agent).
_SESSIONS_REL = Path("musecode") / "xdg-data" / "muse" / "sessions"


class MuseCode(BaseInstalledAgent):
    """Muse Code (`muse exec`) as a harbor installed agent."""

    SUPPORTS_ATIF: bool = True
    SUPPORTS_RESUME: bool = False
    # Muse talks the OpenAI /v1/responses wire protocol to Meta's endpoint.
    # META_API_KEY is the documented winner over any stored login; OPENAI_* are
    # accepted as a fallback so an existing relay export keeps working.
    MODEL_CONNECTION = ModelConnectionSpec(
        default_provider="openai",
        api_key_envs=("META_API_KEY", "OPENAI_API_KEY"),
        base_url_envs=("META_BASE_URL", "OPENAI_BASE_URL"),
        passthrough=True,
    )

    CLI_FLAGS = [
        # Deliberately NOT defaulted: leaving it unset uses muse's own default
        # (high).  No sampling parameter is pinned anywhere in this adapter.
        CliFlag(
            "reasoning_effort",
            cli="--reasoning-effort",
            type="enum",
            choices=[
                "none",
                "minimal",
                "low",
                "medium",
                "high",
                "xhigh",
                "max",
                "ultra",
            ],
        ),
        CliFlag("max_model_steps", cli="--max-model-steps", type="int"),
    ]

    ENV_VARS = [
        # x-session-id required by the Meta relay on every request.  Muse sends
        # it natively via MUSE_CUSTOM_HEADERS -- no proxy needed.
        EnvVar(
            "session_header",
            env="MUSE_SESSION_ID",
            type="str",
            env_fallback="MUSE_SESSION_ID",
        ),
    ]

    def __init__(
        self,
        *args,
        disable_web_tools: bool = True,
        muse_binary_path: str | None = None,
        allow_download: bool = False,
        auth_json_path: str | None = None,
        contributor_mode: str = "on",
        use_proxy: bool | str | None = None,
        proxy_base_url: str | None = None,
        **kwargs,
    ):
        """
        Args:
            disable_web_tools: pass ``--disable-web-tools``.  Default True --
                the failure mode of leaving a web tool on is fail-OPEN (the run
                looks healthy and just scores higher), so it is opt-out.
            muse_binary_path: in-container path of a pre-staged muse binary
                (bind mount or baked image layer).  Checked before any download.
            allow_download: if False, install() refuses to reach the CDN and
                fails loudly instead of silently hanging on a sealed network.
            use_proxy: route the model wire through the in-netns museproxy
                container (harbor_ext/infra/museproxy.yaml) instead of talking
                to api.meta.ai directly.  In this mode the agent container gets
                a PLACEHOLDER key, api.meta.ai must be OFF --allow-agent-host,
                and only ``/v1/**`` plus ``GET /muse-code/models`` are
                reachable -- ``/muse-code/search`` returns 403.  Defaults to
                the MUSE_USE_PROXY env var (unset -> False).
            proxy_base_url: where the proxy listens, as seen from the agent
                container.  Default http://127.0.0.1:8790/v1.
        """
        super().__init__(*args, **kwargs)
        self._disable_web_tools = disable_web_tools
        self._muse_binary_path = muse_binary_path or os.environ.get(
            "MUSE_BINARY_PATH", "/opt/muse/muse"
        )
        if isinstance(allow_download, str):
            allow_download = allow_download.strip().lower() in ("1", "true", "yes", "on")
        self._allow_download = bool(allow_download)
        contributor_mode = str(contributor_mode).strip().lower()
        if contributor_mode not in ("on", "off"):
            raise ValueError("musecode: contributor_mode must be on|off")
        self._contributor_mode = contributor_mode
        # Host path of the subscription auth.json (path only, never content).
        self._auth_json_path = auth_json_path or os.environ.get("MUSE_AUTH_JSON")
        if use_proxy is None:
            use_proxy = os.environ.get("MUSE_USE_PROXY", "")
        # `--ak use_proxy=false` arrives as the STRING "false", and bool("false")
        # is True; parse text explicitly or the flag silently cannot be turned
        # off.
        if isinstance(use_proxy, str):
            use_proxy = use_proxy.strip().lower() in ("1", "true", "yes", "on")
        self._use_proxy = bool(use_proxy)
        self._proxy_base_url = (
            proxy_base_url
            or os.environ.get("MUSE_PROXY_BASE_URL")
            or _DEFAULT_PROXY_BASE_URL
        )
        self._instruction: str | None = None
        # Session-log parse diagnostics.  A corrupt line is dropped by BOTH
        # usage families at once, so `families_agree` stays true while records
        # silently vanish from the bill: that flag validates the SUMMING RULE,
        # not the COMPLETENESS OF THE INPUT.  These counters are the missing
        # half and are reported alongside it, never merged into it.
        self._parse_stats: dict[str, int] = {
            "total_lines_read": 0,
            "malformed_lines": 0,
            "malformed_usage_lines": 0,
        }
        self._malformed_samples: list[dict[str, Any]] = []

    # ------------------------------------------------------------------
    # identity / install
    # ------------------------------------------------------------------
    @staticmethod
    @override
    def name() -> str:
        return "musecode"

    @override
    def get_version_command(self) -> str | None:
        return "MUSE_NO_AUTO_UPDATE=1 muse --version"

    @override
    def parse_version(self, stdout: str) -> str:
        # "Muse Code 1.0.3 (1.0.3-R2198.1)"
        match = re.search(r"\(([^)]+)\)", stdout)
        if match:
            return match.group(1).strip()
        return stdout.strip().splitlines()[0] if stdout.strip() else MUSE_VERSION

    def _install_script(self) -> str:
        version = self._version or MUSE_VERSION
        staged = shlex.quote(self._muse_binary_path)
        url_x86 = shlex.quote(
            _MUSE_URL.format(version=version, file=_ARCH_FILE["x86_64"])
        )
        url_arm = shlex.quote(
            _MUSE_URL.format(version=version, file=_ARCH_FILE["aarch64"])
        )
        return f"""
set -eu
export MUSE_NO_AUTO_UPDATE=1
# --- idempotent probe -------------------------------------------------------
# A sealed task's agent-setup phase does NOT merge --allow-agent-host (that
# allowlist only applies to agent.run()), so a download here fails hard.  When
# the binary is already baked into the image or bind-mounted, skip everything.
if command -v muse >/dev/null 2>&1; then
  echo "musecode: muse already on PATH -> skipping install"
  muse --version
  exit 0
fi
if [ -x {staged} ]; then
  got=$(sha256sum {staged} | cut -d" " -f1)
  if [ "$got" != "{MUSE_SHA256}" ]; then
    echo "musecode: staged binary sha256 mismatch: $got != {MUSE_SHA256}" >&2
    exit 1
  fi
  echo "musecode: using pre-staged binary {staged} (sha256 ok)"
  # symlink, not copy: the binary is 264 MB and copying it into the container
  # layer once per trial saturates a spinning disk.
  ln -sfn {staged} /usr/local/bin/muse
  muse --version
  exit 0
fi
if [ "{int(self._allow_download)}" != "1" ]; then
  echo "musecode: no muse binary present and allow_download=false" >&2
  exit 78
fi
# --- download (only reached on an image without the binary) -----------------
arch=$(uname -m)
case "$arch" in
  x86_64|amd64)  url={url_x86}; want={MUSE_SHA256} ;;
  aarch64|arm64) url={url_arm}; want= ;;
  *) echo "musecode: unsupported arch $arch" >&2; exit 1 ;;
esac
echo "musecode: downloading muse {version} for $arch"
curl -fsSL --retry 3 --retry-delay 5 -o /tmp/muse.download "$url"
if [ -n "$want" ]; then
  got=$(sha256sum /tmp/muse.download | cut -d" " -f1)
  if [ "$got" != "$want" ]; then
    echo "musecode: sha256 mismatch: $got != $want" >&2
    exit 1
  fi
  echo "musecode: sha256 ok"
fi
install -m 0755 /tmp/muse.download /usr/local/bin/muse
rm -f /tmp/muse.download
muse --version
""".strip()

    @override
    async def install(self, environment: BaseEnvironment) -> None:
        # Probe first so a pre-staged install never touches apt (sealed setup).
        probe = await environment.exec(
            command=(
                "command -v muse >/dev/null 2>&1 && echo PATH || "
                f"( [ -x {shlex.quote(self._muse_binary_path)} ] && echo STAGED || echo NONE )"
            ),
        )
        state = (probe.stdout or "").strip().splitlines()[-1:] or ["NONE"]
        if state[0] == "NONE" and self._allow_download:
            await self.ensure_system_dependencies(environment, ("curl",))

        await self.exec_as_root(environment, command=self._install_script())
        await self.exec_as_agent(
            environment,
            command=f"mkdir -p {' '.join(shlex.quote(p) for p in _XDG.values())}",
        )
        await self._assert_header_canary_at_setup(environment)

    async def _assert_header_canary_at_setup(
        self, environment: BaseEnvironment
    ) -> None:
        """Prove MUSE_CUSTOM_HEADERS parses before we spend a real run on it.

        ``--provider echo`` needs neither network nor a key, so this is a free
        check that the (undocumented, newline-separated) header format is still
        accepted by whatever muse build actually got installed.
        """
        env = dict(_XDG)
        # The canary run creates a real muse session. Park it in a SEPARATE
        # data home so it can never be mistaken for the trial's own session
        # when the trajectory parser picks the newest root session.jsonl.
        env["XDG_DATA_HOME"] = f"{_MUSE_LOGS}/xdg-data-setup"
        env["MUSE_NO_AUTO_UPDATE"] = "1"
        env["MUSE_CUSTOM_HEADERS"] = self._custom_headers()
        await self.exec_as_agent(
            environment,
            command=(
                f"mkdir -p {_MUSE_LOGS} && "
                "muse exec --provider echo --approval-mode never "
                "--disable-sandbox "
                f"'musecode setup canary' > {_SETUP_CANARY_TXT} 2>&1 || true; "
                f"if grep -qF {shlex.quote(HEADER_CANARY)} {_SETUP_CANARY_TXT}; then "
                "  echo 'musecode: MUSE_CUSTOM_HEADERS REJECTED by this muse build' >&2; "
                "  exit 1; "
                "fi; "
                "echo 'musecode: MUSE_CUSTOM_HEADERS accepted (canary absent)'"
            ),
            env=env,
        )

    # ------------------------------------------------------------------
    # run
    # ------------------------------------------------------------------
    def _custom_headers(self) -> str:
        """``Name: Value`` lines.  Newline-separated -- commas do NOT split."""
        session_id = (
            self._resolved_env_vars.get("MUSE_SESSION_ID")
            or os.environ.get("MUSE_SESSION_ID")
            or "harbor--musecode"
        )
        headers = [f"x-session-id: {session_id}"]
        return "\n".join(headers)

    def _run_env(self) -> dict[str, str]:
        env = dict(_XDG)
        env["MUSE_NO_AUTO_UPDATE"] = "1"
        env["MUSE_CUSTOM_HEADERS"] = self._custom_headers()
        # NOTE: the API key is deliberately NOT put here -- exec env becomes
        # `docker compose exec -e KEY=value` argv on the host.  See _upload_key.
        return env

    async def _upload_key(self, environment: BaseEnvironment) -> None:
        """Upload the subscription auth.json (0600) -- replaces the API key."""
        if self._use_proxy:
            raise ValueError("musecode: museproxy mode is not supported with subscription auth")
        if not self._auth_json_path:
            raise ValueError("musecode: set MUSE_AUTH_JSON to the host path of the muse login auth.json")
        src = Path(self._auth_json_path)
        if src.stat().st_mode & 0o077:
            raise ValueError("musecode: auth.json must be mode 0600")
        content = src.read_text()
        meta = (json.loads(content).get("providers") or {}).get("meta") or {}
        if meta.get("subs_active") is not True:
            raise ValueError("musecode: auth.json has no active subscription (subs_active!=true)")
        await self.exec_as_agent(
            environment,
            command=(
                f"mkdir -p {_MUSE_LOGS} && "
                f"mkdir -p -m 700 {_AUTH_CONFIG_HOME} {_AUTH_CONFIG_HOME}/muse && "
                f"chmod 700 {_AUTH_CONFIG_HOME} {_AUTH_CONFIG_HOME}/muse"
            ),
        )
        await self._upload_config_text(
            environment, content=content, remote_path=_AUTH_FILE, filename="auth.json"
        )
        await self.exec_as_root(environment, command=f"chmod 600 {_AUTH_FILE}")
        del content
        return

    async def _upload_key_legacy(self, environment: BaseEnvironment) -> None:
        if self._use_proxy:
            # The agent container must never hold the real bearer: museproxy
            # owns it.  muse still needs SOMETHING on stdin to start.
            await self.exec_as_agent(environment, command=f"mkdir -p {_MUSE_LOGS}")
            await self._upload_config_text(
                environment,
                content=_PLACEHOLDER_KEY + "\n",
                remote_path=_KEY_FILE,
                filename="provider-key",
            )
            return
        api_key = self.model_connection.api_key
        if not api_key:
            raise ValueError(
                "musecode: no provider API key. Export META_API_KEY (preferred) "
                "or OPENAI_API_KEY on the harbor host; never pass it with --ae."
            )
        await self.exec_as_agent(environment, command=f"mkdir -p {_MUSE_LOGS}")
        await self._upload_config_text(
            environment,
            content=api_key.strip() + "\n",
            remote_path=_KEY_FILE,
            filename="provider-key",
        )

    def _build_command(self) -> str:
        base_url = self.model_connection.base_url
        if not base_url or base_url.rstrip("/") == _OPENAI_INFERRED_BASE_URL:
            # Nobody asked for api.openai.com; it is harbor's default for the
            # provider slug we borrow. Set META_BASE_URL/OPENAI_BASE_URL to
            # point somewhere else on purpose.
            base_url = MUSE_DEFAULT_BASE_URL
        model = (self.model_name or "").split("/", 1)[-1]
        if not model:
            raise ValueError("musecode: -m/--model is required")
        # Subscription auth: auth.json carries api_base_url, so no --base-url
        # flag (muse withholds the bearer from an unsanctioned flag URL).
        base_url_flag: list[str] = []

        flags = [
            "--json",
            "--provider meta",
            *base_url_flag,
            # Model id is passed VERBATIM -- Meta ids carry no provider prefix
            # (the opposite of opencode's provider/model requirement).
            f"--model {shlex.quote(model)}",
            # Explicit either way; the CLI default (off) is not relied upon.
            f"--contributor-mode {self._contributor_mode}",
            # Without these two a headless run blocks on an approval prompt.
            "--approval-mode never",
            "--disable-sandbox",
            # The LLM approval judge is a second hidden model caller; with
            # approvals off it has nothing to judge, so turn it off too.
            "--approval-judge off",
        ]
        if self._disable_web_tools:
            flags.append("--disable-web-tools")
        declared = self.build_cli_flags()
        if declared:
            flags.append(declared)
        flags.append(f"--prompt-file {_PROMPT_FILE}")

        return (
            f"mkdir -p {_MUSE_LOGS} && "
            # META_API_KEY outranks the stored subscription login: unset it.
            "env -u META_API_KEY -u OPENAI_API_KEY -u META_BASE_URL -u OPENAI_BASE_URL "
            f"muse exec {' '.join(flags)} "
            f"< /dev/null 2> {_STDERR_TXT} "
            f"| stdbuf -oL tee {_STDOUT_JSONL}"
        )

    @override
    @with_prompt_template
    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        self._instruction = instruction
        env = self._run_env()

        if self._use_proxy:
            await self._pin_endpoint_transport(environment)
            await self._await_proxy(environment)
        await self._upload_key(environment)
        await self._upload_config_text(
            environment,
            content=instruction,
            remote_path=_PROMPT_FILE,
            filename="prompt.txt",
        )

        try:
            await self.exec_as_agent(
                environment, command=self._build_command(), env=env
            )
        finally:
            # Surface muse's stderr into the trial log and shred the key file
            # even when the run failed.
            try:
                await self.exec_as_agent(
                    environment,
                    command=(
                        f"cat {_STDERR_TXT} >&2 2>/dev/null || true; "
                        f"rm -rf {_AUTH_CONFIG_HOME} || true"
                    ),
                )
            except Exception:
                pass
            # Runs in `finally` on purpose: a failed run still gets its
            # artifacts collected, so it still needs the workspace clean.
            await self._strip_bytecode(environment)

        await self._assert_header_canary_after_run(environment)


    # ------------------------------------------------------------------
    # proxy mode
    # ------------------------------------------------------------------
    async def _pin_endpoint_transport(self, environment: BaseEnvironment) -> None:
        """Write settings.json pinning the proxy as a sanctioned front door.

        Verified on muse 1.0.3-R2198.1: without this (or a --base-url flag muse
        happens to accept) the run dies with "Meta bearer withheld: base_url is
        off the sanctioned front door".  ``schema_version`` is mandatory -- a
        settings file without it fails every command with "malformed settings
        file".
        """
        settings = {
            "schema_version": 1,
            "endpoint_transport": {
                "base_url": self._proxy_base_url,
                "auth": "bearer",
            },
        }
        await self.exec_as_agent(
            environment,
            command=f"mkdir -p {shlex.quote(str(Path(_SETTINGS_FILE).parent))}",
        )
        await self._upload_config_text(
            environment,
            content=json.dumps(settings, indent=2) + "\n",
            remote_path=_SETTINGS_FILE,
            filename="settings.json",
        )

    async def _await_proxy(self, environment: BaseEnvironment) -> None:
        """Block until museproxy answers on loopback, or fail loudly.

        museproxy runs in its own container that shares the egress sidecar's
        network namespace, so it comes up independently of this container's
        setup.  Without this gate the first model call races the proxy and the
        whole run dies on a connection refused.
        """
        parsed = urlparse(self._proxy_base_url)
        host = parsed.hostname or "127.0.0.1"
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
        # `if` rather than `&&`: a failing AND-list would trip `set -e` if the
        # exec wrapper ever enables it, turning a normal retry into a crash.
        snippet = (
            "import socket;"
            f'socket.create_connection(("{host}",{port}),1).close()'
        )
        probe = (
            "for i in $(seq 1 120); do "
            f"if python3 -c {shlex.quote(snippet)} 2>/dev/null || "
            f"(exec 3<>/dev/tcp/{host}/{port}) 2>/dev/null; then "
            "echo museproxy-ready; exit 0; fi; "
            "sleep 0.5; done; echo museproxy-UNREACHABLE >&2; exit 1"
        )
        result = await self.exec_as_agent(environment, command=probe)
        if "museproxy-ready" not in (result.stdout or ""):
            raise RuntimeError(
                f"musecode: museproxy not reachable at {host}:{port}. Did you "
                "pass --extra-docker-compose harbor_ext/infra/museproxy.yaml "
                "and export MUSE_PROXY_SRC_HOST_PATH / MUSE_KEY_HOST_PATH?"
            )

    async def _strip_bytecode(self, environment: BaseEnvironment) -> None:
        """Remove __pycache__/*.pyc/*.pyo from the workspace before collection.

        Never repairs or rewrites anything else: the .py count is compared
        before and after and a mismatch is logged loudly.  The counts are
        written next to the other diagnostics so the cleanup is observable
        rather than silent.
        """
        try:
            result = await self.exec_as_agent(
                environment, command=_PYCACHE_CLEANUP
            )
        except Exception as exc:
            self.logger.warning(f"musecode: bytecode cleanup failed: {exc}")
            return
        line = (result.stdout or "").strip().splitlines()
        summary = line[-1] if line else "musecode-pycache-cleanup no-output"
        self.logger.info(summary)
        try:
            (self.logs_dir / "musecode" / "pycache-cleanup.txt").write_text(
                summary + "\n"
            )
        except OSError as exc:
            self.logger.debug(f"musecode: could not write pycache-cleanup.txt: {exc}")

    async def _assert_header_canary_after_run(
        self, environment: BaseEnvironment
    ) -> None:
        result = await environment.exec(
            command=(
                f"grep -cF {shlex.quote(HEADER_CANARY)} {_STDERR_TXT} 2>/dev/null "
                "|| true"
            ),
        )
        count = (result.stdout or "0").strip().splitlines()[-1:] or ["0"]
        try:
            hits = int(count[0])
        except ValueError:
            hits = 0
        if hits:
            raise NonZeroAgentExitCodeError(
                "musecode: muse rejected MUSE_CUSTOM_HEADERS -- the x-session-id "
                "header was NOT sent upstream. Treat this run as invalid."
            )

    # ------------------------------------------------------------------
    # trajectory
    # ------------------------------------------------------------------
    @property
    def _sessions_root(self) -> Path:
        return self.logs_dir / _SESSIONS_REL

    def _session_files(self) -> tuple[Path | None, list[Path]]:
        """Return (root session.jsonl, [sub-agent session.jsonl, ...]).

        Layout: ``sessions/YYYY/MM/DD/<uuid>/session.jsonl`` plus, under the
        same directory, ``subagent/<uuid>/session.jsonl`` for each hidden
        reminder agent.  Sub-agent traffic is real spend and is invisible to
        ``muse export``, so it is collected here explicitly.
        """
        root_dir = self._sessions_root
        if not root_dir.is_dir():
            return None, []
        candidates = [
            p
            for p in root_dir.rglob("session.jsonl")
            if "subagent" not in p.relative_to(root_dir).parts
        ]
        if not candidates:
            return None, []
        root = max(candidates, key=lambda p: p.stat().st_mtime)
        subs = sorted((root.parent / "subagent").rglob("session.jsonl"))
        return root, subs

    def _read_jsonl(self, path: Path) -> list[dict[str, Any]]:
        """Parse a session JSONL, COUNTING what it had to skip.

        Malformed lines are never repaired or guessed at -- a dropped record is
        reported as dropped, because inventing a plausible number is worse than
        an honest gap.  Raw bytes are used (not read_text) so the recorded byte
        offset points at the real file position of the bad line.
        """
        out: list[dict[str, Any]] = []
        try:
            raw = path.read_bytes()
        except OSError:
            return out
        offset = 0
        for chunk in raw.split(b"\n"):
            start = offset
            offset += len(chunk) + 1
            line = chunk.strip()
            if not line:
                continue
            self._parse_stats["total_lines_read"] += 1
            try:
                obj = json.loads(line)
            except (json.JSONDecodeError, UnicodeDecodeError):
                text = line.decode("utf-8", errors="replace")
                carries_usage = (
                    "goal_usage_attribution" in text or "model_completed" in text
                )
                self._parse_stats["malformed_lines"] += 1
                if carries_usage:
                    self._parse_stats["malformed_usage_lines"] += 1
                if len(self._malformed_samples) < _MAX_MALFORMED_SAMPLES:
                    try:
                        name = str(path.relative_to(self.logs_dir))
                    except (ValueError, AttributeError):
                        name = path.name
                    self._malformed_samples.append(
                        {
                            "file": name,
                            "byte_offset": start,
                            "line_bytes": len(chunk),
                            "carries_usage": carries_usage,
                            "head_120": text[:120],
                        }
                    )
                continue
            if isinstance(obj, dict):
                out.append(obj)
        return out

    @staticmethod
    def _inner_event(record: dict[str, Any]) -> dict[str, Any]:
        payload = record.get("payload")
        if not isinstance(payload, dict):
            return {}
        event = payload.get("event")
        return event if isinstance(event, dict) else {}

    @classmethod
    def _usage_of(cls, record: dict[str, Any]) -> dict[str, int] | None:
        """Usage for ONE model call, or None.

        Only ``model_completed`` counts.  Every call is *also* logged as
        ``goal_usage_attribution`` with byte-identical numbers; summing both
        families doubles the bill.  Confirmed on a 3-call run: both families
        summed to exactly 70663 in / 579 out, and the provider's own wire usage
        for the main agent was 70663 in / 579 out.
        """
        event = cls._inner_event(record)
        if event.get("kind") != "model_completed":
            return None
        usage = event.get("usage")
        if not isinstance(usage, dict):
            return None
        out = {}
        for key in (
            "input_tokens",
            "output_tokens",
            "reasoning_tokens",
            "cached_tokens",
            "cache_read_tokens",
            "cache_write_tokens",
        ):
            value = usage.get(key)
            out[key] = int(value) if isinstance(value, (int, float)) else 0
        return out

    @classmethod
    def _sum_usage(
        cls, records: list[dict[str, Any]], owner: str | None = None
    ) -> dict[str, int]:
        """Authoritative per-session token total.

        Rule (team convention, cross-checked against the provider wire):
        count ONLY ``goal_usage_attribution`` records whose
        ``record.usage_family == "provider"`` and ``record.quantity.reported``
        is true, de-duplicated by ``record.usage_id``.

        Rejected on purpose:
          * ``usage_family == "tool"`` rows -- all-zero, ``reported: false``.
          * summing this family AND ``model_completed`` -- they are two views of
            the SAME call with identical numbers; together they read exactly 2x.
          * adding ``reasoning_tokens`` to ``output_tokens`` -- reasoning is a
            SUBSET of output here (input + output == total_tokens on the wire).
            NOTE: opencode's convention is the opposite (its output excludes
            reasoning and must be added). Do not share a summing routine.
        """
        total = {
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "calls": 0,
        }
        seen: set[str] = set()
        for record in records:
            event = cls._inner_event(record)
            if event.get("kind") != "goal_usage_attribution":
                continue
            attribution = event.get("record")
            if not isinstance(attribution, dict):
                continue
            if attribution.get("usage_family") != "provider":
                continue
            # 1.4.13: reminder children are attributed INLINE in the root
            # session with owner_type "reminder_child" (no subagent/ dir).
            # owner="main" -> main_root only; owner="other" -> everything else.
            owner_type = (attribution.get("owner") or {}).get("owner_type")
            if owner == "main" and owner_type != "main_root":
                continue
            if owner == "other" and owner_type == "main_root":
                continue
            quantity = attribution.get("quantity")
            if not isinstance(quantity, dict) or quantity.get("reported") is not True:
                continue
            usage_id = attribution.get("usage_id")
            if usage_id is not None:
                if usage_id in seen:
                    continue
                seen.add(usage_id)
            total["calls"] += 1
            for key in (
                "input_tokens",
                "output_tokens",
                "reasoning_tokens",
                "cached_tokens",
            ):
                value = quantity.get(key)
                if isinstance(value, (int, float)):
                    total[key] += int(value)
        return total

    @classmethod
    def _sum_usage_crosscheck(cls, records: list[dict[str, Any]]) -> dict[str, int]:
        """Independent total from the ``model_completed`` family.

        Not used for the bill -- written next to it so a reviewer can see the
        two views agree. If they ever diverge, muse changed its logging and the
        accounting must be re-derived from the wire before trusting either.
        """
        total = {
            "input_tokens": 0,
            "output_tokens": 0,
            "reasoning_tokens": 0,
            "cached_tokens": 0,
            "calls": 0,
        }
        for record in records:
            usage = cls._usage_of(record)
            if usage is None:
                continue
            total["calls"] += 1
            for key in (
                "input_tokens",
                "output_tokens",
                "reasoning_tokens",
                "cached_tokens",
            ):
                total[key] += usage[key]
        return total

    def _cli_run_usage(self) -> dict[str, Any] | None:
        """Last ``run.usage`` record on the --json stdout (1.4.13+).

        Main run only (children_included=false) plus the subscription
        allowance snapshot; a cross-check, never the bill.
        """
        path = self.logs_dir / "musecode" / "musecode.jsonl"
        last = None
        runs: list[dict[str, Any]] = []
        try:
            with path.open(errors="replace") as fh:
                for line in fh:
                    if '"run.usage"' not in line:
                        continue
                    try:
                        rec = json.loads(line)
                    except json.JSONDecodeError:
                        continue
                    if rec.get("payload_type") == "run.usage":
                        last = rec.get("payload")
                        runs.append(last)
        except OSError:
            return None
        if last is None:
            return None
        # One exec can hold several run segments (e.g. a background-task
        # notice re-opens the turn); sum them so the cross-check is complete.
        summed = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0, "cached_tokens": 0, "calls": 0}
        for run in runs:
            for m in run.get("models") or []:
                for k in summed:
                    summed[k] += int(m.get(k) or 0)
        return {**last, "run_segments": len(runs), "models_summed_all_segments": summed}

    def _build_trajectory(self) -> Trajectory | None:
        root_path, sub_paths = self._session_files()
        if root_path is None:
            return None
        root = self._read_jsonl(root_path)
        if not root:
            return None
        root.sort(key=lambda r: r.get("sequence") or 0)

        session_id = root_path.parent.name
        model_name = self.model_name or "unknown"
        for record in root:
            if record.get("payload_type") == "run.model.configured":
                payload = record.get("payload") or {}
                model_name = payload.get("model_id") or model_name

        steps: list[Step] = []
        step_id = 1
        # Usage arrives on its OWN record (``model_completed``) which the log
        # writes AFTER the assistant output it belongs to, so metrics cannot be
        # attached inline. Collect both in sequence order and pair them at the
        # end by response_id. Totals are summed independently of this pairing,
        # so a pairing miss never changes the bill.
        usages: list[dict[str, int]] = []
        step_response_ids: dict[int, str] = {}

        if self._instruction:
            steps.append(
                Step(step_id=step_id, source="user", message=self._instruction)
            )
            step_id += 1

        def _iso(record: dict[str, Any]) -> str | None:
            micros = record.get("recorded_at")
            if not isinstance(micros, (int, float)):
                return None
            try:
                from datetime import datetime, timezone

                return datetime.fromtimestamp(
                    micros / 1_000_000, tz=timezone.utc
                ).isoformat()
            except (OSError, ValueError, OverflowError):
                return None

        def _metrics(usage: dict[str, int]) -> Metrics:
            return Metrics(
                prompt_tokens=usage["input_tokens"],
                completion_tokens=usage["output_tokens"],
                cached_tokens=usage["cached_tokens"] or None,
                cost_usd=None,
                # reasoning_tokens is a SUBSET of output_tokens, reported for
                # visibility only; adding it to completion_tokens would double
                # count.
                extra=(
                    {"reasoning_tokens": usage["reasoning_tokens"]}
                    if usage["reasoning_tokens"]
                    else None
                ),
            )

        for record in root:
            event = self._inner_event(record)
            kind = event.get("kind")
            if kind == "model_completed":
                usage = self._usage_of(record)
                if usage is not None:
                    usages.append(usage)
                continue

            if kind == "assistant_tool_calls_committed":
                tool_calls: list[ToolCall] = []
                for call in event.get("tool_calls") or []:
                    if not isinstance(call, dict):
                        continue
                    raw_args = call.get("args")
                    try:
                        args = (
                            json.loads(raw_args)
                            if isinstance(raw_args, str)
                            else (raw_args or {})
                        )
                    except json.JSONDecodeError:
                        args = {"_raw": raw_args}
                    if not isinstance(args, dict):
                        args = {"_value": args}
                    tool_calls.append(
                        ToolCall(
                            tool_call_id=call.get("call_id") or call.get("id") or "",
                            # Muse declares ONE namespace tool ("muse") on the
                            # wire but the session log records the dispatched
                            # sub-tool name (bash, write_file, web_search, ...),
                            # which is what an auditor actually needs.
                            function_name=call.get("name") or "muse",
                            arguments=args,
                        )
                    )
                if not tool_calls:
                    continue
                steps.append(
                    Step(
                        step_id=step_id,
                        timestamp=_iso(record),
                        source="agent",
                        message="(tool use)",
                        model_name=model_name,
                        tool_calls=tool_calls,
                    )
                )
                if rid := event.get("response_id"):
                    step_response_ids[step_id] = rid
                step_id += 1

            elif kind == "assistant_message_committed":
                text = event.get("text") or ""
                if not text:
                    continue
                steps.append(
                    Step(
                        step_id=step_id,
                        timestamp=_iso(record),
                        source="agent",
                        message=text,
                        model_name=model_name,
                    )
                )
                if rid := event.get("response_id"):
                    step_response_ids[step_id] = rid
                step_id += 1

            elif kind == "tool_result_batch_committed":
                for result in event.get("results") or []:
                    if not isinstance(result, dict):
                        continue
                    call_id = result.get("tool_call_id") or ""
                    content = result.get("text") or ""
                    for step in reversed(steps):
                        if step.source != "agent" or not step.tool_calls:
                            continue
                        if any(tc.tool_call_id == call_id for tc in step.tool_calls):
                            observation_result = ObservationResult(
                                source_call_id=call_id, content=str(content)
                            )
                            if step.observation is None:
                                step.observation = Observation(
                                    results=[observation_result]
                                )
                            else:
                                step.observation.results.append(observation_result)
                            break

        if not steps:
            return None

        # Pair usage records to assistant turns: one model call produces one
        # response_id, which may surface as a tool-call step and/or a message
        # step. Give the usage to the first step of each response_id group, in
        # order. A mismatch just leaves per-step metrics empty.
        ordered_rids: list[str] = []
        for step in steps:
            rid = step_response_ids.get(step.step_id)
            if rid and rid not in ordered_rids:
                ordered_rids.append(rid)
        rid_to_usage = dict(zip(ordered_rids, usages))
        seen_rids: set[str] = set()
        for step in steps:
            rid = step_response_ids.get(step.step_id)
            if not rid or rid in seen_rids:
                continue
            seen_rids.add(rid)
            if (usage := rid_to_usage.get(rid)) is not None:
                step.metrics = _metrics(usage)

        # main = main_root rows only (cross-checked against model_completed,
        # which 1.4.13 logs for the main agent only); sub = reminder_child
        # rows inline in the root (1.4.13) + any legacy subagent/ sessions.
        main = self._sum_usage(root, owner="main")
        main_xcheck = self._sum_usage_crosscheck(root)
        blank = {"input_tokens": 0, "output_tokens": 0, "reasoning_tokens": 0,
                 "cached_tokens": 0, "calls": 0}
        sub = self._sum_usage(root, owner="other")
        sub_xcheck = dict(sub)
        for path in sub_paths:
            records = self._read_jsonl(path)
            part = self._sum_usage(records)
            part_x = self._sum_usage_crosscheck(records)
            for key in sub:
                sub[key] += part[key]
                sub_xcheck[key] += part_x[key]
        crosscheck = {
            key: main_xcheck[key] + sub_xcheck[key] for key in main_xcheck
        }
        main_agrees = all(main_xcheck[k] == main[k] for k in main_xcheck)
        families_agree = all(
            crosscheck[key] == main[key] + sub[key] for key in crosscheck
        )

        total_prompt = main["input_tokens"] + sub["input_tokens"]
        total_completion = main["output_tokens"] + sub["output_tokens"]
        total_cached = main["cached_tokens"] + sub["cached_tokens"]

        # Write the split next to the trajectory: a reviewer must be able to see
        # how much of the bill the hidden reminder agents ate.
        try:
            (self.logs_dir / "musecode-usage.json").write_text(
                json.dumps(
                    {
                        "main_agent": main,
                        "sub_agents": sub,
                        "sub_agent_sessions": [p.parent.name for p in sub_paths],
                        "sub_agent_session_count": len(sub_paths),
                        "crosscheck_model_completed": crosscheck,
                        "families_agree": families_agree,
                        "main_agent_agrees_model_completed": main_agrees,
                        "reminder_note": "1.4.13: sub_agents = inline "
                        "reminder_child rows (wire model = catalog "
                        "background_agent_model muse-spark-1.3[-contributor], effort low, "
                        "measured via local capture 2026-10-24)",
                        "cli_run_usage_stdout": self._cli_run_usage(),
                        # Independent of families_agree ON PURPOSE: a malformed
                        # line disappears from both families simultaneously, so
                        # agreement can never reveal it.  Non-zero here is a
                        # DATA-QUALITY flag on the totals above.
                        "total_lines_read": self._parse_stats["total_lines_read"],
                        "malformed_lines": self._parse_stats["malformed_lines"],
                        "malformed_usage_lines": self._parse_stats[
                            "malformed_usage_lines"
                        ],
                        "malformed_samples": self._malformed_samples,
                        "totals": {
                            "prompt_tokens": total_prompt,
                            "completion_tokens": total_completion,
                            "cached_tokens": total_cached,
                            "model_calls": main["calls"] + sub["calls"],
                        },
                        "notes": [
                            "output_tokens INCLUDES reasoning_tokens -- never add "
                            "them (opencode is the opposite; do not share a "
                            "summing routine)",
                            "malformed_lines>0 means whole records were "
                            "unreadable and are missing from BOTH families -- "
                            "families_agree cannot detect that and stays true; "
                            "treat the totals as a lower bound, and never "
                            "reconstruct a dropped line",
                            "billed family: goal_usage_attribution with "
                            "usage_family=provider and reported=true, deduped by "
                            "usage_id; model_completed is the same calls again "
                            "and summing both reads exactly 2x",
                            "sub-agent sessions are invisible to `muse export` "
                            "-- measured 36% of input / 78% of output tokens",
                        ],
                    },
                    indent=2,
                )
            )
        except OSError:
            pass

        return Trajectory(
            schema_version="ATIF-v1.6",
            session_id=session_id,
            agent=Agent(
                name="musecode",
                version=self._version or MUSE_VERSION,
                model_name=model_name,
            ),
            steps=steps,
            final_metrics=FinalMetrics(
                total_prompt_tokens=total_prompt or None,
                total_completion_tokens=total_completion or None,
                total_cached_tokens=total_cached or None,
                total_cost_usd=None,
                total_steps=len(steps),
            ),
        )

    @override
    def populate_context_post_run(self, context: AgentContext) -> None:
        try:
            trajectory = self._build_trajectory()
        except Exception:
            self.logger.debug("musecode: failed to build trajectory", exc_info=True)
            return
        if trajectory is None:
            return

        try:
            (self.logs_dir / "trajectory.json").write_text(
                format_trajectory_json(trajectory.to_json_dict())
            )
        except OSError as exc:
            self.logger.debug(f"musecode: could not write trajectory.json: {exc}")

        if trajectory.final_metrics:
            metrics = trajectory.final_metrics
            context.cost_usd = metrics.total_cost_usd
            context.n_input_tokens = metrics.total_prompt_tokens or 0
            context.n_output_tokens = metrics.total_completion_tokens or 0
            context.n_cache_tokens = metrics.total_cached_tokens or 0
