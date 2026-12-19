# Compatibility

The first release was researched and tested with Codex CLI `0.174.0-alpha.17`. The maintained target surfaces are native Codex CLI and local clients using the same Codex home. Managed policy, cloud execution, and client-specific session settings can determine what a particular chat receives. Start a new session after changing the global layer.

## Codex home

The pinned Codex implementation reads a nonempty `CODEX_HOME` and canonicalizes the directory. Otherwise it uses the platform's user home and appends `.codex`. The manager follows the same order after its explicit `--codex-home` option, and an installation can create a fresh target before invoking Codex there. The optional model prompt path is relative to the installed configuration. [Pinned Codex home resolver](https://github.com/openai/codex/blob/097a2c3a077df104c771fd85e4707ed8030b0579/codex-rs/utils/home-dir/src/lib.rs)

Named roles use the native Codex home `agents/` directory. This release's probe also checks the Codex home skill location `skills/`. If a future binary drops that discovery location, the probe reports the loss before an install or upgrade. A global `AGENTS.override.md` takes precedence over guidance in `AGENTS.md`. More specific project instructions continue to apply. [Subagents](https://developers.openai.com/codex/subagents) · [Skills](https://developers.openai.com/codex/skills) · [AGENTS.md discovery](https://developers.openai.com/codex/guides/agents-md)

Desktop clients can supply their own developer instructions when starting a session. The native loader gives that value precedence over the global TOML field. Autonomous and High-fidelity put their main engineering guidance in global `AGENTS.md` for fresh Desktop and CLI sessions. An isolated startup test supplies a session-level override and checks that the High-fidelity workflow and skill advertisements still appear. [Pinned Codex config merge](https://github.com/openai/codex/blob/097a2c3a077df104c771fd85e4707ed8030b0579/codex-rs/core/src/config/mod.rs#L4497) · [Desktop issue report](https://github.com/openai/codex/issues/18259)

## Executable discovery

The manager tries these sources in order.

1. An explicit `--codex-bin` argument (`-CodexBin` in PowerShell) or the `CODEX_HARNESS_CODEX_BIN` environment variable. Both accept a path or a command name. An unusable explicit selection is an error.
2. The image of a running Codex Desktop backend or managed Codex daemon where the OS exposes it. Running bundled backends take precedence over running relocated copies and managed daemons.
3. Desktop's `CODEX_CLI_PATH` hint, then executables on `PATH`. Invalid or unavailable candidates in automatic discovery are skipped. [Desktop path hint](https://github.com/openai/codex/issues/54635)
4. Registered Windows Desktop packages, known app bundles, the absolute `CODEX_INSTALL_DIR` directory, and the platform's default standalone CLI directory. Windows uses the current user's package registration and the system package location. macOS checks system and user application folders. [Windows installer layout](https://github.com/openai/codex/blob/main/scripts/install/install.ps1) · [macOS bundled layout](https://github.com/openai/codex/issues/63315)
5. Managed package selections under `CODEX_HOME` and known runtime caches. Windows also checks Desktop's relocated `OpenAI/Codex/bin` location under `LOCALAPPDATA`. Linux and WSL can discover a native CLI or managed package without inheriting a Windows app's environment. [Managed runtime layout](https://github.com/openai/codex/tree/main/codex-rs/app-server-daemon#installation-and-update-cases) · [Windows runtime cache layout](https://github.com/openai/codex/issues/40700)

Each selected executable must report a Codex version and complete strict app-server startup in a temporary Codex home. Doctor then checks the specific installed profile against that executable and reports its path, discovery method, and version. Discovery uses existing processes and locations without editing PATH or application files.

## Binary updates and doctor

Doctor parses the target's global TOML, checks blocks and component bytes against the installed manifest, and looks for known explicit precedence and name conflicts. Use `doctor --project PATH` to check a specific project's config for overriding instruction settings. Runtime prompts and policy can add other constraints.

For the current binary, an isolated startup first verifies that strict config rejects a deliberately unknown field, then tests the requested settings. An offline prompt-input dump checks developer instructions, global conventions, role definitions, and skill advertisements. This procedure uses a separate file-based credential store. It checks generated settings natively and verifies existing user TOML structurally. It does not activate the user's MCP servers, hooks, plugins, or sign-in. [Codex configuration reference](https://developers.openai.com/codex/config-reference)

Starting with Codex 0.176, the native startup catalog omits skill descriptions by default. The probe checks the skill name and its resolved local file locator in the isolated catalog, including abbreviated paths from the skill roots table. This supports the compact catalog and catalogs with full or truncated descriptions while still detecting a missing skill. The High-fidelity routing rules identify skills by name, and the installer respects existing skill-description settings. [Codex skill discovery](https://developers.openai.com/codex/skills)

An updated Codex build can pass the same checks without requiring a source pin change. A missing validator, rejected key, or undiscovered component stops installation or repair. The existing installation can still be removed without launching Codex. Experimental compaction is validated as a setting. Its behavior depends on which compaction path the client and model use. Default profiles retain the native base and compaction instructions. [Pinned config schema](https://github.com/openai/codex/blob/097a2c3a077df104c771fd85e4707ed8030b0579/codex-rs/core/config.schema.json) · [Codex hooks](https://developers.openai.com/codex/hooks)
