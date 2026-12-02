"""Politique restrictive Codex, construite depuis la base de confiance hors du ticket."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

from trial.launcher import Adapter, Context
from trial.policy import Policy, Refusal, git

VERSION = 'codex-cli 0.163.0-alpha.10.2'
TRUST = ('.git', '.agents', '.codex', '.aws', '.claude', '.github', 'docs/agents',
         'plugins/forge/hooks', 'plugins/forge/scripts/trial')
DISABLED = ('multi_agent', 'multi_agent_v2', 'apps', 'plugins', 'remote_plugin',
            'browser_use', 'browser_use_external', 'computer_use', 'in_app_browser',
            'in_app_local_automation', 'image_generation', 'artifact', 'code_mode',
            'code_mode_host', 'unified_exec', 'hooks', 'memories', 'skill_search',
            'skill_mcp_dependency_install', 'workspace_dependencies',
            'request_permissions_tool', 'use_legacy_landlock', 'daemon_auto_start',
            'web_search_cached', 'web_search_request', 'standalone_web_search',
            'api_key_cyber_access_programs', 'api_key_model_discovery', 'auth_elicitation',
            'background_paginated_rollout_migration', 'codex_apps_mcp_2026_07_28',
            'mcp_2026_07_28', 'mentions_v2', 'remote_control', 'tool_suggest',
            'windows_sandbox_service')


def build(policy: Policy) -> dict[str, Any]:
    """Aucun repli de plateforme ; les préfixes protégés viennent du commit figé."""
    if sys.platform != 'linux' or policy.tool != 'codex':
        raise Refusal('PREUVE_ABSENTE')
    paths = [policy.worktree / path for path in TRUST]
    tracked = git(policy.root, 'ls-tree', '-r', '-z', '--name-only', policy.base).split('\0')
    for prefix in policy.config.get('protected-path', ()):
        prefix = prefix.strip()
        if not prefix or Path(prefix).is_absolute() or '..' in Path(prefix).parts:
            raise Refusal('CONFIG_INVALIDE')
        paths.extend(policy.worktree / name for name in tracked if name and name.startswith(prefix))
    return configuration(policy.worktree, paths)


def configuration(worktree: Path, readonly: list[Path]) -> dict[str, Any]:
    """Un seul chemin inscriptible, aucun accès réseau ni socket autorisé."""
    filesystem = {':root': 'read', str(worktree): 'write'}
    filesystem.update({str(path): 'read' for path in readonly})
    return {
        'default_permissions': 'forge_trial', 'approval_policy': 'never',
        'web_search': 'disabled', 'features': dict.fromkeys(DISABLED, False),
        'permissions': {'forge_trial': {'filesystem': filesystem, 'network': {
            'enabled': False, 'dangerously_allow_all_unix_sockets': False,
            'unix_sockets': {},
        }}},
        'mcp_servers': {}, 'plugins': {'_default': {'enabled': False}},
        'apps': {'_default': {'enabled': False, 'destructive_enabled': False,
                              'open_world_enabled': False}},
        'analytics': {'enabled': False}, 'feedback': {'enabled': False},
    }


def verify(actual: dict[str, Any], wanted: dict[str, Any]) -> None:
    """Refuser les réglages absents, mélangés ou élargis dans config/read."""
    if not isinstance(actual, dict):
        raise Refusal('CONFIG_INVALIDE')
    if any(actual.get(key) is not None for key in ('sandbox_mode', 'sandbox_workspace_write', 'profile')):
        raise Refusal('CONFIG_INVALIDE')
    def without_nulls(value: Any) -> Any:
        if isinstance(value, dict):
            return {key: without_nulls(item) for key, item in value.items() if item is not None}
        return value

    for key, value in wanted.items():
        if without_nulls(actual.get(key)) != value:
            raise Refusal('CONFIG_INVALIDE')
    # Une couche peut ajouter une autre surface ou des instructions non couvertes.
    for key in ('experimental_network', 'notify', 'instructions', 'developer_instructions',
                'model_instructions_file', 'model_providers'):
        if actual.get(key):
            raise Refusal('CONFIG_INVALIDE')


def environment(home: Path) -> dict[str, str]:
    """Ne transmettre aucun identifiant, socket, proxy ni configuration de la session."""
    return {
        'PATH': os.defpath, 'HOME': str(home), 'USERPROFILE': str(home),
        'CODEX_HOME': str(home / '.codex'), 'XDG_CONFIG_HOME': str(home / '.config'),
        'XDG_CACHE_HOME': str(home / '.cache'), 'XDG_DATA_HOME': str(home / '.local/share'),
        'TMPDIR': str(home / 'tmp'), 'LANG': 'C.UTF-8',
    }


def toml(config: dict[str, Any], prefix: tuple[str, ...] = ()) -> str:
    """Sérialiser uniquement les tables, chaînes et booléens de cette politique."""
    lines = ['[' + '.'.join(json.dumps(part) for part in prefix) + ']'] if prefix else []
    for key, value in config.items():
        if not isinstance(value, dict):
            lines.append(json.dumps(key) + ' = ' + json.dumps(value))
    for key, value in config.items():
        if isinstance(value, dict):
            lines.append(toml(value, (*prefix, key)))
    return '\n'.join(lines) + '\n'


class CodexAdapter(Adapter):
    """Préparer la politique, sans accepter un relevé de sondes comme autorisation d'agent."""

    def probe(self, context: Context) -> None:
        if context.policy is None:
            raise Refusal('PREUVE_ABSENTE')
        build(context.policy)
        # Gardes, descendants, gel et publication ne sont pas prouvés par ces sondes.
        raise Refusal('PREUVE_ABSENTE')
