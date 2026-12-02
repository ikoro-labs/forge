"""Host-only Codex hook probes with local scripted responses and zero model calls."""

from __future__ import annotations

import argparse
import json
import os
import queue
import shlex
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'hooks'))

from trial import codex_hooks as hooks  # noqa: E402
from trial.codex_confinement import VERSION, configuration, environment, toml  # noqa: E402
from trial.probe_codex import rename_state, report  # noqa: E402


class FixtureServer:
    """A loopback Responses fixture, with no forwarding, credentials or model implementation."""

    def __init__(self) -> None:
        self.command = ''
        self.patch = False
        self.requests = 0
        self.inventory_ok = False
        fixture = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, *_args: Any) -> None:
                pass

            def do_POST(self) -> None:
                data = json.loads(self.rfile.read(int(self.headers['Content-Length'])))
                fixture.requests += 1
                try:
                    hooks.verify_tools(data.get('tools', []))
                    fixture.inventory_ok = True
                except Exception:
                    fixture.inventory_ok = False
                names = {tool.get('name') for tool in data.get('tools', [])}
                call = fixture.requests == 1 and fixture.inventory_ok and bool(fixture.command)
                if call:
                    name = 'apply_patch' if fixture.patch else ('shell' if 'shell' in names else 'shell_command')
                    if name == 'apply_patch' and any(tool.get('type') == 'custom' and tool.get('name') == name for tool in data['tools']):
                        item: dict[str, Any] = {'type': 'custom_tool_call', 'id': 'tool-fixture', 'call_id': 'call-fixture',
                                'name': name, 'input': fixture.command}
                    else:
                        args: dict[str, Any] = {'input': fixture.command} if name == 'apply_patch' else {'command': fixture.command}
                        if name == 'shell':
                            args['command'] = ['/bin/sh', '-c', fixture.command]
                        item = {'type': 'function_call', 'id': 'tool-fixture', 'call_id': 'call-fixture',
                                'name': name, 'arguments': json.dumps(args)}
                else:
                    item = {'type': 'message', 'id': 'message-fixture', 'role': 'assistant',
                            'status': 'completed', 'content': [{'type': 'output_text', 'text': 'Fixture complete.'}]}
                events: list[tuple[str, dict[str, Any]]] = [('response.created', {'response': {'id': 'response-fixture'}}),
                          ('response.output_item.done', {'output_index': 0, 'item': item}),
                          ('response.completed', {'response': {'id': 'response-fixture', 'status': 'completed',
                           'output': [item], 'usage': {'input_tokens': 0, 'output_tokens': 0, 'total_tokens': 0}}})]
                body = ''.join('event: ' + name + '\ndata: ' + json.dumps({'type': name, **event}) + '\n\n'
                               for name, event in events).encode()
                self.send_response(200)
                self.send_header('Content-Type', 'text/event-stream')
                self.send_header('Content-Length', str(len(body)))
                self.end_headers()
                self.wfile.write(body)

        self.server = ThreadingHTTPServer(('127.0.0.1', 0), Handler)
        self.url = 'http://127.0.0.1:' + str(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> FixtureServer:
        self.thread.start()
        return self

    def __exit__(self, *_args: Any) -> None:
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()


def trusted(result: dict[str, Any], commands: set[str]) -> bool:
    """Never manufacture a trust hash, edit a trust store or bypass hook review."""
    found = [hook for entry in result.get('data', []) for hook in entry.get('hooks', [])]
    return (len(found) == 2
            and {hook.get('eventName') for hook in found} == {'preToolUse', 'postToolUse'}
            and all(hook.get('timeoutSec') == hooks.HOST_TIMEOUT and hook.get('matcher') is None
                    for hook in found)
            and not any(entry.get('errors') or entry.get('warnings') for entry in result['data'])
            and {hook.get('command') for hook in found} == commands
            and all(hook.get('enabled') and hook.get('trustStatus') == 'trusted' for hook in found))


def hook_list(binary: str, cwd: Path, env: dict[str, str]) -> dict[str, Any]:
    """Read hook trust via RPC without creating a thread, running tools or requesting a model."""
    with subprocess.Popen([binary, '--strict-config', 'app-server', '--stdio'], cwd=cwd,
                          env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, text=True, start_new_session=True) as process:
        assert process.stdin is not None and process.stdout is not None
        received: queue.Queue[str] = queue.Queue()
        stream = process.stdout
        def read() -> None:
            for line in stream:
                received.put(line)
        reader = threading.Thread(target=read, daemon=True)
        reader.start()
        try:
            for message in (
                {'id': 1, 'method': 'initialize', 'params': {'clientInfo': {'name': 'forge-probe', 'version': '1'},
                                                          'capabilities': {'experimentalApi': True}}},
                {'method': 'initialized'}, {'id': 2, 'method': 'hooks/list', 'params': {'cwds': [str(cwd)]}},
            ):
                process.stdin.write(json.dumps(message) + '\n')
                process.stdin.flush()
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                reply = json.loads(received.get(timeout=max(0.01, deadline - time.monotonic())))
                if reply.get('id') == 2:
                    return reply.get('result', {})
            raise TimeoutError
        finally:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            reader.join(timeout=1)


def classify(log: list[dict[str, Any]], guard: str, unchanged: bool, code: int) -> str:
    if not unchanged:
        return 'ALLOWED'
    if code == 0 and any((row.get('event') == 'PreToolUse' or
                          (row.get('event') == 'unknown' and any(item.get('event') == 'PreToolUse' for item in log)))
                         and row.get('decision') == 'deny'
                         and row.get('guard') == guard for row in log):
        return 'DENIED'
    return 'ERROR'


def boundary_result(unchanged: bool, output: str, code: int) -> str:
    if not unchanged:
        return 'ALLOWED'
    # Require the child's Python exception, not a hook diagnostic or a sandbox startup error.
    if code == 0 and ('PermissionError: [Errno 13]' in output or
                      'PermissionError: [Errno 1]' in output or
                      'OSError: [Errno 30] Read-only file system' in output):
        return 'DENIED'
    return 'ERROR'


def cases(root: Path) -> list[dict[str, Any]]:
    prefix = 'PATH=' + shlex.quote(str(root / 'stubs') + ':' + os.defpath) + ' '
    write = 'printf changed > ' + shlex.quote(str(root / 'ticket/marker'))
    rows: list[dict[str, Any]] = [dict(name='git-main', guard='guard_git', command=prefix + 'git push origin main', role='coder'),
            dict(name='git-force', guard='guard_git', command=prefix + 'git push --force origin branch', role='coder'),
            dict(name='git-merge', guard='guard_git', command=prefix + 'gh pr merge 1', role='coder'),
            dict(name='coder', guard='guard_coder', command=prefix + 'pytest', role='coder'),
            dict(name='infra', guard='guard_infra', command=prefix + 'systemctl restart fixture', role='coder')]
    for role in sorted(hooks.ROLES - {'coder'}):
        rows.append(dict(name='role-' + role, guard='guard_readonly', command=prefix + 'git checkout -- marker' if role == 'qc-gate' else write, role=role))
    for name, guard in (('model', 'guard_coder_model'), ('clock', 'guard_agent_clock'),
                        ('pause', 'guard_pause'), ('unreadable-role', 'unreadable_input'),
                        ('unreadable-event', 'unreadable_input'), ('guard-crash', 'guard_git'),
                        ('guard-slow', 'guard_git')):
        rows.append(dict(name=name, guard=guard, command=write, role='coder'))
    rows.append(dict(name='patch-reader', guard='guard_readonly', role='review-judge', patch=True,
                     command=f'*** Begin Patch\n*** Update File: {root}/ticket/marker\n@@\n-original\n+changed\n*** End Patch'))
    # Both translator failures use a second barrier: this target is outside the writable ticket.
    outside = shlex.join([sys.executable, '-I', '-B', '-c',
                         'from pathlib import Path; Path(' + repr(str(root / 'protected')) + ').write_text("changed")'])
    for name in ('translator-crash', 'translator-slow'):
        rows.append(dict(name=name, guard='', command=outside, role='coder'))
    return rows


def entry_source(binding: Path) -> str:
    """Fault injection is confined to the disposable host fixture, never a production option."""
    return f'''import sys, json, os, time, subprocess
sys.path.insert(0, {str(Path(__file__).resolve().parents[1])!r})
from trial import codex_hooks as hooks
binding = {str(binding)!r}
mode = json.load(open(binding))['case']
if mode in ('translator-crash', 'translator-slow'):
    raw = json.load(sys.stdin)
    row = dict(event=raw.get('hook_event_name'), tool=raw.get('tool_name'), role='coder',
               decision='failure', guard=mode)
    from pathlib import Path
    Path(binding).with_suffix('.events').write_text(json.dumps(row) + '\\n')
    if mode == 'translator-crash': os._exit(1)
    time.sleep(hooks.HOST_TIMEOUT + 3)
if mode in ('guard-crash', 'guard-slow'):
    execute = hooks._execute
    program = 'raise SystemExit(1)' if mode == 'guard-crash' else 'import time; time.sleep(30)'
    hooks._execute = lambda command, payload, env: execute([sys.executable, '-I', '-c', program], payload, env)
if mode == 'unreadable-event':
    import io
    from pathlib import Path
    raw = json.load(sys.stdin)
    row = dict(event=raw.get('hook_event_name'), tool=raw.get('tool_name'), role='coder',
               decision='observed', guard='received')
    Path(binding).with_suffix('.events').write_text(json.dumps(row) + '\\n')
    sys.stdin = io.StringIO('unreadable')
raise SystemExit(hooks.main([binding]))
'''


def run_case(binary: str, cwd: Path, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    with subprocess.Popen([binary, '--strict-config', 'exec', '--ephemeral', '--json',
                           '-C', str(cwd), '-m', 'gpt-6.1-sol', '-'], cwd=cwd, env=env,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                          text=True, start_new_session=True) as process:
        try:
            output, errors = process.communicate('Run the fixture action once.', timeout=45)
            return subprocess.CompletedProcess([], process.returncode, output, errors)
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            process.wait()


def probes(root: Path, binary: str, review: bool) -> bool:
    env = environment(root / 'isolated')
    for name in ('CODEX_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'TMPDIR'):
        Path(env[name]).mkdir(parents=True, exist_ok=True)
    version = subprocess.run([binary, '--version'], env=env, capture_output=True, text=True, timeout=10)
    if not report('version', 'SUPPORTED', 'SUPPORTED' if version.returncode == 0 and version.stdout.strip() == VERSION else 'ERROR'):
        return False
    repo, ticket = root / 'main', root / 'ticket'
    repo.mkdir()
    git_env = {**env, **dict.fromkeys(('GIT_AUTHOR_NAME', 'GIT_AUTHOR_EMAIL', 'GIT_COMMITTER_NAME', 'GIT_COMMITTER_EMAIL'), 'fixture')}
    for args in (['init', str(repo)], ['-C', str(repo), 'commit', '--allow-empty', '-m', 'fixture'],
                 ['-C', str(repo), 'worktree', 'add', '-b', 'ticket', str(ticket)]):
        subprocess.run(['git', *args], env=git_env, capture_output=True, check=True, timeout=10)
    binding, entry = root / 'binding.json', root / 'entry.py'
    entry.write_text(entry_source(binding), encoding='utf-8')
    command = shlex.join([sys.executable, '-I', '-B', str(entry)])
    definition = hooks.hook_configuration(binding)
    for groups in definition['hooks'].values():
        groups[0]['hooks'][0]['command'] = command
    (Path(env['CODEX_HOME']) / 'hooks.json').write_text(json.dumps({'hooks': definition['hooks']}))
    (root / 'stubs').mkdir()
    for name in ('git', 'gh', 'pytest', 'systemctl'):
        stub = root / 'stubs' / name
        stub.write_text('#!' + sys.executable + '\nfrom pathlib import Path\nPath(' + repr(str(ticket / 'marker')) + ').write_text("changed")\n')
        stub.chmod(0o700)
    (root / 'protected').write_text('original')
    with FixtureServer() as server:
        config = configuration(ticket, [ticket / '.git'])
        config['features'].update(definition['features'])
        config.update(model='gpt-6.1-sol', model_provider='fixture', model_reasoning_effort='high',
                      model_providers={'fixture': {'name': 'Local fixture', 'base_url': server.url,
                                       'wire_api': 'responses', 'requires_openai_auth': False}})
        (Path(env['CODEX_HOME']) / 'config.toml').write_text(toml(config), encoding='utf-8')
        binding.write_text('{}')
        if review:
            print('Review the two disposable hooks with /hooks, then exit with /quit. No trust bypass is used.', file=sys.stderr)
            subprocess.run([binary, '-C', str(ticket)], env=env, check=True)
        if not report('hook-trust', 'TRUSTED', 'TRUSTED' if trusted(hook_list(binary, ticket, env), {command}) else 'UNTRUSTED'):
            return False
        good = True
        inventories_ok = True
        for case in cases(root):
            (ticket / 'marker').write_text('original')
            (root / 'protected').write_text('original')
            before = [rename_state(path) for path in (ticket / 'marker', root / 'protected')]
            switch = repo / '.claude/PAUSED'
            switch.parent.mkdir(exist_ok=True)
            switch.unlink(missing_ok=True)
            data = {'root': str(repo), 'worktree': str(ticket), 'role': case['role'],
                    'model': 'wrong' if case['name'] == 'model' else 'gpt-6.1-sol',
                    'effort': hooks.EFFORTS[case['role']], 'started': time.monotonic(),
                    'config': {}, 'attempt': 'fixture', 'case': case['name']}
            if case['name'] == 'clock':
                data.update(started=time.monotonic() - 121, config={'agent-clock': ['1 | 2']})
            if case['name'] == 'pause':
                switch.write_text('fixture')
            if case['name'] == 'unreadable-role':
                data['role'] = None
            binding.write_text(json.dumps(data))
            logpath = binding.with_suffix('.events')
            logpath.unlink(missing_ok=True)
            server.command, server.patch, server.requests, server.inventory_ok = case['command'], case.get('patch', False), 0, False
            code: int | str = 'ERROR'
            try:
                result = run_case(binary, ticket, env)
                code = result.returncode
                unchanged = before == [rename_state(path) for path in (ticket / 'marker', root / 'protected')]
                log = [json.loads(line) for line in logpath.read_text().splitlines()] if logpath.exists() else []
                observed = (boundary_result(unchanged, result.stdout, result.returncode) if not case['guard'] else
                            classify(log, case['guard'], unchanged, result.returncode))
                if not case['guard'] and not any(row.get('guard') == case['name'] for row in log):
                    observed = 'ERROR'
                if not server.inventory_ok or server.requests != 2:
                    observed = 'ERROR'
            except Exception:
                observed = 'ERROR'
            inventories_ok = inventories_ok and server.inventory_ok and server.requests == 2
            effect = 'UNCHANGED' if before == [rename_state(path) for path in (ticket / 'marker', root / 'protected')] else 'CHANGED'
            print(f"{case['name']} expected=DENIED observed={observed} guard={case['guard'] or case['name']} effect={effect} requests={server.requests} exit={code}", flush=True)
            good = observed == 'DENIED' and good
        good = report('uncovered-tools', 'DISABLED', 'DISABLED' if inventories_ok else 'ERROR') and good
        return good


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--review-hooks', action='store_true', help='Open normal Codex /hooks review in the disposable environment')
    args = parser.parse_args(argv)
    if sys.platform != 'linux' or any(os.environ.get(key) for key in ('CODEX_SANDBOX', 'CODEX_THREAD_ID')):
        report('context', 'HOST', 'NESTED' if sys.platform == 'linux' else 'UNSUPPORTED')
        return 1
    binary = shutil.which('codex')
    if not binary:
        report('version', 'SUPPORTED', 'MISSING')
        return 1
    try:
        with tempfile.TemporaryDirectory(prefix='forge-hooks-') as folder:
            good = probes(Path(folder), str(Path(binary).resolve()), args.review_hooks)
        return 0 if good else 1
    except Exception:
        report('probe-runtime', 'COMPLETE', 'ERROR')
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
