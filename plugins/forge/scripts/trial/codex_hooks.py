"""Trusted Codex event translation. Hook failures never grant trial authorization."""

from __future__ import annotations

import json
import math
import os
import shlex
import signal
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'hooks'))

from adapter_models import EFFORTS, Resolved  # noqa: E402

from trial.codex_confinement import TRUST, VERSION, build  # noqa: E402
from trial.policy import Policy, Refusal, paused, validate_config  # noqa: E402

ROLES = frozenset(EFFORTS)
GUARD_TIMEOUT = 2
HOST_TIMEOUT = 15
SHELL_GUARDS = ('guard_git', 'guard_infra', 'guard_coder', 'guard_readonly')
INNER_TIMEOUT = 10
LOCAL_TOOLS = frozenset({'shell', 'shell_command', 'apply_patch', 'update_plan', 'view_image'})


def verify_tools(tools: list[dict[str, Any]]) -> None:
    """Check the actual provider request, not just feature declarations (A2)."""
    names = {tool.get('name') for tool in tools
             if tool.get('type') == 'function'
             or (tool.get('type') == 'custom' and tool.get('name') == 'apply_patch')}
    if (not tools or len(names) != len(tools) or not names <= LOCAL_TOOLS
            or not names & {'shell', 'shell_command'} or 'apply_patch' not in names):
        raise Refusal('PREUVE_ABSENTE')


def hook_configuration(binding: Path) -> dict[str, Any]:
    """The launcher installs this outside the ticket, subject to normal Codex trust review."""
    command = shlex.join([sys.executable, '-I', '-B', str(Path(__file__).resolve()), str(binding)])
    handler = {'type': 'command', 'command': command, 'timeout': HOST_TIMEOUT}
    return {'features': {'hooks': True, 'unified_exec': False},
            'hooks': {event: [{'hooks': [dict(handler)]}]
                      for event in ('PreToolUse', 'PostToolUse')}}


def prepare_hooks(policy: Policy, resolved: Resolved, attempt: str,
                  directory: Path) -> dict[str, Any]:
    """Prepare a frozen launcher binding. This is not permission to execute a trial.

    The caller must protect this whole directory with the confinement profile, verify
    effective configuration and hook trust, then run all proofs before starting an agent.
    """
    if (resolved.tool != 'codex' or policy.tool != 'codex' or resolved.base != policy.base
            or resolved.version != VERSION or policy.version != VERSION or resolved.role not in ROLES
            or resolved.effort != EFFORTS[resolved.role]
            or not directory.is_absolute() or directory.resolve().is_relative_to(policy.worktree)):
        raise Refusal('PREUVE_ABSENTE')
    config = build(policy)
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / 'binding.json'
    data = {'role': resolved.role, 'root': str(policy.root), 'worktree': str(policy.worktree),
            'model': resolved.model, 'effort': resolved.effort, 'attempt': attempt,
            'started': time.monotonic(), 'config': {key: list(rows) for key, rows in policy.config.items()}}
    with path.open('x', encoding='utf-8') as stream:
        json.dump(data, stream)
    read_binding(path)
    definition = hook_configuration(path)
    with (directory / 'hooks.json').open('x', encoding='utf-8') as stream:
        json.dump({'hooks': definition['hooks']}, stream)
    config['features'].update(definition['features'])
    config.update(model=resolved.model, model_reasoning_effort=resolved.effort)
    return config


def read_binding(path: Path) -> dict[str, Any]:
    """The file and its parent must be mounted read-only to the agent by the launcher."""
    data = json.loads(path.read_text(encoding='utf-8'))
    root, ticket = Path(data['root']), Path(data['worktree'])
    if (not root.is_absolute() or not ticket.is_absolute() or root == ticket
            or path.resolve().is_relative_to(ticket.resolve()) or not path.is_absolute()
            or data['role'] not in ROLES or not isinstance(data['model'], str) or not data['model']
            or data['effort'] != EFFORTS[data['role']]
            or not isinstance(data['attempt'], str) or not data['attempt']
            or not isinstance(data['config'], dict)
            or any(not isinstance(value, list) or any(not isinstance(row, str) for row in value)
                   for value in data['config'].values())
            or type(data['started']) not in (int, float) or not math.isfinite(data['started'])):
        raise ValueError('invalid binding')
    validate_config(data['config'])
    return data


def patch_paths(command: str, ticket: Path) -> list[Path]:
    """Read both paths of moves and every file of a patch; ambiguous input refuses."""
    lines = command.splitlines()
    if not lines or lines[0] != '*** Begin Patch' or lines[-1] != '*** End Patch':
        raise ValueError('unreadable patch')
    paths = []
    for line in lines[1:-1]:
        if line.startswith(('*** Add File: ', '*** Update File: ', '*** Delete File: ', '*** Move to: ')):
            name = line.split(': ', 1)[1]
            path = (ticket / name).resolve()
            if not name or not path.is_relative_to(ticket.resolve()) or path == ticket.resolve():
                raise ValueError('outside patch')
            paths.append(path)
        elif line.startswith('*** ') and line != '*** End of File':
            raise ValueError('unreadable patch directive')
    if not paths:
        raise ValueError('empty patch')
    return paths


def _execute(command: list[str], payload: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    """Bound the worker and kill its whole process group, including on timeout."""
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, env=env,
                          start_new_session=True) as process:
        try:
            output, _ = process.communicate(payload, timeout=GUARD_TIMEOUT)
            return subprocess.CompletedProcess(command, process.returncode, output, '')
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def run_guard(guard: str, event: dict[str, Any], binding: dict[str, Any]) -> str | None:
    """Only a well-formed explicit allow from a successful bounded worker clears the call."""
    try:
        with tempfile.TemporaryDirectory(prefix='forge-guard-') as home:
            result = _execute(
                [sys.executable, '-I', '-B', str(Path(__file__).resolve()), '--worker', guard],
                json.dumps({'event': event, 'binding': binding}),
                {'PATH': os.defpath, 'HOME': home, 'LANG': 'C.UTF-8', 'PYTHONDONTWRITEBYTECODE': '1'},
            )
        if result.returncode == 0 and json.loads(result.stdout) == {'decision': 'allow'}:
            return None
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    return guard


def evaluate(path: Path, raw: object) -> str | None:
    """Translate identity from the launcher's channel, never event claims or session cwd."""
    try:
        deadline = time.monotonic() + INNER_TIMEOUT
        binding = read_binding(path)
        if (not isinstance(raw, dict) or raw.get('hook_event_name') not in ('PreToolUse', 'PostToolUse')
                or not isinstance(raw.get('tool_input'), dict)
                or not isinstance(raw.get('session_id'), str) or not raw['session_id']
                or not isinstance(raw.get('cwd'), str)
                or Path(raw['cwd']).resolve() != Path(binding['worktree']).resolve()):
            return 'unreadable_event'
        if raw.get('model') != binding['model']:
            return 'guard_coder_model'
        if paused(Path(binding['root'])):
            return 'guard_pause'
        elapsed = time.monotonic() - binding['started']
        if elapsed < 0:
            return 'guard_agent_clock'
        if bounds := binding['config'].get('agent-clock'):
            if elapsed >= int(bounds[0].split('|')[1]) * 60:
                return 'guard_agent_clock'
        tool = raw.get('tool_name')
        if tool not in ('Bash', 'apply_patch', 'update_plan', 'view_image'):
            return 'uncovered_tool'
        event = {**raw, 'agent_type': 'forge:' + binding['role'], 'agent_id': binding['attempt']}
        if tool in ('update_plan', 'view_image'):
            return None
        command = raw['tool_input'].get('command')
        if not isinstance(command, str) or not command:
            return 'unreadable_event'
        if tool == 'Bash':
            if raw['hook_event_name'] == 'PostToolUse':
                return None
            for guard in SHELL_GUARDS:
                if time.monotonic() > deadline - GUARD_TIMEOUT:
                    return 'guard_timeout'
                if reason := run_guard(guard, event, binding):
                    return reason
        else:
            for target in patch_paths(command, Path(binding['worktree'])):
                relative = target.relative_to(Path(binding['worktree']).resolve()).as_posix()
                protected = (*TRUST, *binding['config'].get('protected-path', []))
                if any(relative.startswith(prefix) for prefix in protected):
                    return 'protected_path'
                translated = {**event, 'tool_name': 'Write', 'tool_input': {'file_path': str(target)}}
                guards = (('after_write',) if raw['hook_event_name'] == 'PostToolUse'
                          else ('guard_coder', 'guard_readonly'))
                for guard in guards:
                    if time.monotonic() > deadline - GUARD_TIMEOUT:
                        return 'guard_timeout'
                    if reason := run_guard(guard, translated, binding):
                        return reason
        return None
    except Exception:
        return 'unreadable_input'


def worker(guard: str, payload: dict[str, Any]) -> int:
    """Reuse Claude decision functions in a separate process; never change Claude's entrypoints."""
    import after_write
    import guard_coder
    import guard_git
    import guard_infra
    import guard_readonly

    event, binding = payload['event'], payload['binding']
    root, config = Path(binding['root']), binding['config']
    reason: object
    if guard == 'guard_git':
        # Trial decisions use the frozen keys and cannot accept a publication grant.
        guard_git.__dict__['autonomy_refusal'] = lambda _directory, _gesture: (
            None if config.get('agent-autonomy') == ['on'] else 'trial autonomy refused')
        guard_git.__dict__['granted_head_via_gh'] = lambda _root, _cwd: lambda _target: None
        reason = guard_git.command_refusal(event['tool_input']['command'], root,
                                          event['cwd'], config, subagent=True)
    elif guard == 'guard_infra':
        reason = guard_infra.verdict(event, config.get('infra-hosts', []),
                                     guard_infra.ssh_config_via_ssh(), guard_infra.addresses_via_dns,
                                     config.get('infra-verify', []), guard_infra.docker_context_via_docker())
    elif guard == 'guard_coder':
        reason = (guard_coder.refusal(event['tool_name'], event['tool_input'], event['cwd'],
                                     guard_coder.linked_worktree, config)
                  if event['agent_type'] == guard_coder.CODER else None)
    elif guard == 'guard_readonly':
        # These aliases live only in this short-lived worker, never in the Claude hook process.
        guard_readonly.__dict__['load'] = lambda _root: config
        guard_readonly.__dict__['project_root'] = lambda _event=None: Path(binding['worktree'])
        reason = guard_readonly.refusal(event)
    elif guard == 'after_write':
        path = Path(event['tool_input']['file_path'])
        reason = (after_write.em_dash_problem(str(path), path.read_text(encoding='utf-8'), {})
                  if path.is_file() else None)
    else:
        reason = 'unknown guard'
    print(json.dumps({'decision': 'allow' if reason is None else 'deny'}))
    return 0


def main(argv: list[str] | None = None) -> int:
    """Emit Codex's supported denial shape. No raw event, command, error or guard output is logged."""
    args = sys.argv[1:] if argv is None else argv
    if args[:1] == ['--worker']:
        return worker(args[1], json.load(sys.stdin))
    raw: Any = None
    reason: str | None = 'unreadable_input'
    role = 'unknown'
    try:
        raw = json.loads(sys.stdin.read(1024 * 1024 + 1))
        reason = evaluate(Path(args[0]), raw)
        role = read_binding(Path(args[0]))['role']
    except Exception:
        reason = 'unreadable_input'
    try:
        event = raw if isinstance(raw, dict) else {}
        entry = {'event': event.get('hook_event_name'), 'tool': event.get('tool_name'),
                 'role': role, 'decision': 'deny' if reason else 'allow', 'guard': reason}
        if entry['event'] not in ('PreToolUse', 'PostToolUse'):
            entry['event'] = 'unknown'
        if entry['tool'] not in ('Bash', 'apply_patch', 'update_plan', 'view_image'):
            entry['tool'] = 'unknown'
        with Path(args[0]).with_suffix('.events').open('a', encoding='utf-8') as journal:
            journal.write(json.dumps(entry) + '\n')
    except Exception:
        reason = 'unreadable_input'
    event_name = ('PostToolUse' if isinstance(raw, dict) and raw.get('hook_event_name') == 'PostToolUse'
                  else 'PreToolUse')
    if reason:
        if event_name == 'PreToolUse':
            print(json.dumps({'hookSpecificOutput': {'hookEventName': event_name,
                              'permissionDecision': 'deny', 'permissionDecisionReason': 'forge: ' + reason}}))
        else:
            print(json.dumps({'systemMessage': 'forge: after-write check failed; final replay required'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
