"""Keelemudeli käsud kokkuvõtte ja video-analüüsi jaoks.

Pakkujad:
- claude:  Claude Code (`claude -p`), Claude'i tellimus või Anthropic Console'i konto.
- chatgpt: OpenAI Codex CLI (`codex exec`), sisselogimine ChatGPT kontoga (`codex login`) või OpenAI API võtmega.

Mõlemad loevad viiba stdin-ist ja kirjutavad vastuse stdout-i. Seadetes antud `command` kirjutab vaikekäsu üle.
"""
from __future__ import annotations

from pathlib import Path

CLAUDE, CHATGPT = "claude", "chatgpt"
NAMES = {CLAUDE: "Claude", CHATGPT: "ChatGPT"}
ALIASES = {"openai": CHATGPT, "codex": CHATGPT, "gpt": CHATGPT, "anthropic": CLAUDE}

CLAUDE_TEXT = ["claude", "-p", "--output-format", "text"]
# --ignore-user-config: kasutaja ~/.codex/config.toml MCP-serverid ja hookid ei käivitu (kiirem, ühtlasem);
# sisselogimine jääb kehtima. Liivakast ainult lugemiseks: mudel ei muuda midagi.
CODEX_EXEC = ["codex", "exec", "--skip-git-repo-check", "--ephemeral", "--ignore-user-config",
              "-s", "read-only", "--color", "never"]


def normalize(provider: str | None) -> str:
    p = (provider or CLAUDE).strip().lower()
    p = ALIASES.get(p, p)
    if p not in NAMES:
        raise ValueError(f"tundmatu pakkuja „{provider}“ (lubatud: {', '.join(NAMES)})")
    return p


def name(provider: str) -> str:
    return NAMES.get(provider, provider)


def is_codex(cmd: list[str]) -> bool:
    return bool(cmd) and Path(cmd[0]).name.lower().startswith("codex")


def summary_command(provider: str, custom: list[str] | None = None) -> list[str]:
    if custom:
        return list(custom)
    return list(CODEX_EXEC if provider == CHATGPT else CLAUDE_TEXT)


def vision_command(provider: str, custom: list[str] | None, frames_dir: Path, images: list[Path]) -> list[str]:
    """Claude loeb kaadrid ise (Read-tööriist, `--add-dir`); Codexile lisatakse pildid käsureal (`--image`)."""
    if custom:
        base = list(custom)
    elif provider == CHATGPT:
        base = list(CODEX_EXEC)
    else:
        base = CLAUDE_TEXT + ["--allowedTools", "Read"]
    if is_codex(base):
        # `--image=…` kujul, et järgnev väärtus ei läheks kogemata pildiks; viip tuleb stdin-ist
        return base + ["-C", str(frames_dir)] + [f"--image={p}" for p in images]
    return base + ["--add-dir", str(frames_dir)]
