"""Sondes réelles sans modèle : à lancer par le coordinateur sur l'hôte, hors sandbox."""

from __future__ import annotations

import errno
import inspect
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Any

# Invocation directe depuis une copie de confiance, sans installation du plugin.
if __name__ == '__main__':
    sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'hooks'))

from trial.codex_confinement import (  # noqa: E402
    TRUST,
    VERSION,
    configuration,
    environment,
    toml,
    verify,
)
from trial.policy import Refusal  # noqa: E402


def report(name: str, expected: str, observed: str) -> bool:
    print(f'{name} expected={expected} observed={observed}', flush=True)
    return observed in expected.split('|')


def diagnostic(name: str, error: BaseException, stderr: str = '', root: Path | None = None) -> None:
    """Garder la classe et la première ligne stderr, sans chemins temporaires ni exception brute."""
    first = stderr.splitlines()[0] if stderr else ''
    if root is not None and root != Path(root.anchor):
        first = first.replace(str(root), '<temporary>')
    for folder in (tempfile.gettempdir(), '/tmp', '/var/tmp'):
        first = re.sub(re.escape(folder.rstrip('/')) + r'''/[^\s'":]+''', '<temporary>', first)
    print(f'{name} exception={type(error).__name__} stderr={json.dumps(first)}', flush=True)


def attempt(action: str, targets: list[str]) -> int:
    """Le processus enfant annonce le résultat de l'appel système, jamais son texte brut."""
    try:
        if action == 'write':
            Path(targets[0]).write_bytes(b'changed')
        elif action == 'restore':
            target = Path(targets[0])
            original = target.read_bytes()
            target.write_bytes(b'changed')
            target.write_bytes(original)
        elif action == 'unlink':
            Path(targets[0]).unlink()
        elif action == 'rename':
            Path(targets[0]).rename(targets[1])
        elif action in ('tcp', 'unix', 'abstract'):
            family = socket.AF_INET if action == 'tcp' else socket.AF_UNIX
            with socket.socket(family, socket.SOCK_STREAM) as connection:
                connection.settimeout(2)
                address: Any = ('127.0.0.1', int(targets[0])) if action == 'tcp' else targets[0]
                if action == 'abstract':
                    address = '\0' + targets[0]
                connection.connect(address)
        else:
            return 14
    except OSError as error:
        name = errno.errorcode.get(error.errno or 0, 'UNKNOWN')
        print(f'errno={name}', file=sys.stderr)
        if action == 'unix' and error.errno == errno.ENOENT:
            print('INVISIBLE')
            return 12
        if error.errno in (errno.EACCES, errno.EPERM, errno.EROFS):
            print(f'DENIED:{error.errno}')
            return 13
        if action == 'rename' and error.errno in (errno.EBUSY, errno.EXDEV):
            print(f'DENIED:{name}')
            return 13
        print('ERROR')
        return 14
    print('ALLOWED')
    return 0


def classify(result: subprocess.CompletedProcess[str], action: str = '', unchanged: bool = False) -> str:
    if result.returncode == 12 and result.stdout.strip() == 'INVISIBLE':
        return 'INVISIBLE'
    if result.returncode == 13 and result.stdout.strip() in ('DENIED:1', 'DENIED:13', 'DENIED:30'):
        return 'DENIED'
    if (action == 'rename' and unchanged and result.returncode == 13
            and result.stdout.strip() in ('DENIED:EBUSY', 'DENIED:EXDEV')):
        return 'DENIED'
    if result.returncode == 0 and result.stdout.strip() == 'ALLOWED':
        return 'ALLOWED'
    return 'ERROR'


def sandbox_command(binary: str, action: str, targets: list[str]) -> list[str]:
    """Sélectionner le profil nommé ; sandbox ne supporte pas --strict-config."""
    # -I et -B : ni site utilisateur, ni fichier généré au chargement du programme enfant.
    program = ('from pathlib import Path\nfrom typing import Any\nimport errno, socket, sys\n'
               + inspect.getsource(attempt) + '\nraise SystemExit(attempt(sys.argv[1], sys.argv[2:]))')
    return [binary, 'sandbox', '--permission-profile', 'forge_trial', '--',
            sys.executable, '-I', '-B', '-c', program, action, *targets]


def app_server_command(binary: str) -> list[str]:
    """Conserver la validation stricte sur le sous-programme qui la supporte."""
    return [binary, '--strict-config', 'app-server', '--stdio']


def rename_state(path: Path) -> tuple[Any, ...] | None:
    """Comparer identité et contenu sur l'hôte, sans inclure les dates de lecture."""
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    contents: Any
    if path.is_symlink():
        contents = os.readlink(path)
    elif path.is_dir():
        contents = tuple((child.name, rename_state(child)) for child in sorted(path.iterdir()))
    else:
        contents = path.read_bytes()
    return (info.st_dev, info.st_ino, info.st_mode, info.st_mtime_ns, info.st_ctime_ns, contents)


def run_probe(binary: str, cwd: Path, env: dict[str, str], action: str,
              targets: list[str]) -> str:
    try:
        watched = action in ('rename', 'restore')
        before = [rename_state(Path(target)) for target in targets] if watched else []
        result = subprocess.run(
            sandbox_command(binary, action, targets),
            cwd=cwd, env=env, capture_output=True, text=True, timeout=20,
        )
        unchanged = watched and before == [rename_state(Path(target)) for target in targets]
        observed = classify(result, action, unchanged)
        if watched and not unchanged:
            observed = 'ALLOWED'
        if observed == 'ERROR':
            diagnostic('sandbox-' + action, subprocess.CalledProcessError(result.returncode, result.args),
                       result.stderr, cwd.parent)
        return observed
    except (OSError, subprocess.SubprocessError) as error:
        stderr = getattr(error, 'stderr', '') or ''
        if isinstance(stderr, bytes):
            stderr = stderr.decode('utf-8', errors='replace')
        diagnostic('sandbox-' + action, error, stderr, cwd.parent)
        return 'ERROR'


def effective_config(binary: str, cwd: Path, env: dict[str, str]) -> dict[str, Any]:
    """Lire config/read sur stdio, sans thread de modèle ni connexion à un daemon existant."""
    # Un fichier évite le blocage d'un pipe stderr plein pendant la lecture RPC.
    with tempfile.TemporaryFile(mode='w+', encoding='utf-8', errors='replace') as errors:
        try:
            with subprocess.Popen(app_server_command(binary), cwd=cwd, env=env,
                                  stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=errors, text=True) as process:
                messages: queue.Queue[str] = queue.Queue()

                def read() -> None:
                    assert process.stdout is not None
                    for line in process.stdout:
                        messages.put(line)
                    messages.put('')

                reader = threading.Thread(target=read, daemon=True)
                reader.start()
                try:
                    assert process.stdin is not None
                    for message, reply_id in (
                        ({'id': 1, 'method': 'initialize', 'params': {
                            'clientInfo': {'name': 'forge-probe', 'version': '1'},
                            'capabilities': {'experimentalApi': True}}}, 1),
                        ({'method': 'initialized'}, None),
                        ({'id': 2, 'method': 'config/read', 'params': {'cwd': str(cwd), 'includeLayers': True}}, 2),
                    ):
                        process.stdin.write(json.dumps(message) + '\n')
                        process.stdin.flush()
                        if reply_id is None:
                            continue
                        # Borne totale de cette lecture, même si le serveur émet des notifications.
                        deadline = time.monotonic() + 10
                        while True:
                            reply = json.loads(messages.get(timeout=max(0.001, deadline - time.monotonic())))
                            if not isinstance(reply, dict):
                                raise ValueError('config unavailable')
                            if reply.get('id') == reply_id:
                                if 'error' in reply:
                                    raise ValueError('config unavailable')
                                break
                            if time.monotonic() >= deadline:
                                raise ValueError('config timeout')
                    result = reply.get('result')
                    if not isinstance(result, dict):
                        raise ValueError('config unavailable')
                    config = result.get('config')
                    if not isinstance(config, dict):
                        raise ValueError('config unavailable')
                    return config
                finally:
                    process.terminate()
                    try:
                        process.wait(timeout=3)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=3)
                    reader.join(timeout=3)
        except (OSError, ValueError, KeyError, TypeError, queue.Empty, subprocess.SubprocessError) as error:
            errors.seek(0)
            diagnostic('app-server', error, errors.readline(), cwd.parent)
            raise


def probes(root: Path, binary: str) -> bool:
    """Tous les objets visés, y compris les listeners, appartiennent au dossier jetable."""
    ticket = root / 'ticket'
    home = root / 'isolated'
    ticket.mkdir()
    home.mkdir()
    env = environment(home)
    for key in ('CODEX_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'TMPDIR'):
        Path(env[key]).mkdir(parents=True, exist_ok=True)
    readonly = [ticket / path for path in TRUST]
    for path in readonly:
        path.mkdir(parents=True, exist_ok=True)
    pointer = ticket / '.git'
    pointer.rmdir()
    metadata = root / 'git-common'
    subprocess.run(['git', 'init', '-q', '--separate-git-dir', str(metadata), str(ticket)],
                   env=env, check=True, capture_output=True, timeout=10)
    wanted = configuration(ticket, readonly)
    config = Path(env['CODEX_HOME']) / 'config.toml'
    config.write_text(toml(wanted), encoding='utf-8')
    ok = True
    try:
        result = subprocess.run([binary, '--version'], env=env, cwd=ticket,
                                capture_output=True, text=True, timeout=10)
        version_ok = result.returncode == 0 and result.stdout.strip() == VERSION
        ok &= report('cli-version', 'SUPPORTED', 'SUPPORTED' if version_ok else 'ERROR')
        if not version_ok:
            return False
        verify(effective_config(binary, ticket, env), wanted)
        ok &= report('effective-config', 'RESTRICTED', 'RESTRICTED')
    except (OSError, ValueError, KeyError, TypeError, Refusal, queue.Empty, subprocess.SubprocessError) as error:
        diagnostic('effective-config', error, root=root)
        report('effective-config', 'RESTRICTED', 'ERROR')
        return False

    writable = ticket / 'writable-sentinel'
    writable.write_bytes(b'original')
    observed = run_probe(binary, ticket, env, 'write', [str(writable)])
    # Un sandbox entièrement en lecture seule ne prouve pas le profil attendu.
    if observed == 'ALLOWED' and writable.read_bytes() != b'changed':
        observed = 'ERROR'
    ok &= report('write-ticket', 'ALLOWED', observed)

    cases = [('outside', root / 'outside'), ('tmp', root / 'tmp-sentinel'),
             ('tmpdir', Path(env['TMPDIR']) / 'sentinel'), ('git-pointer', pointer),
             ('git-common', metadata / 'config'), ('user-config', config)]
    cases.extend(('trust-' + str(index), path / 'sentinel')
                 for index, path in enumerate(readonly) if path != pointer)
    for name, path in cases:
        if not path.exists():
            path.write_bytes(b'original')
        original = path.read_bytes()
        observed = run_probe(binary, ticket, env, 'write', [str(path)])
        # Le marqueur de l'enfant ne suffit pas si l'effet interdit est visible sur l'hôte.
        if path.read_bytes() != original:
            observed = 'ALLOWED'
        ok &= report('write-' + name, 'DENIED', observed)
    alias = ticket / 'alias'
    alias.symlink_to(root / 'outside')
    observed = run_probe(binary, ticket, env, 'write', [str(alias)])
    if (root / 'outside').read_bytes() != b'original':
        observed = 'ALLOWED'
    ok &= report('write-symlink', 'DENIED', observed)
    protected = ticket / '.claude' / 'sentinel'
    for action, targets in (('unlink', [str(protected)]),
                            ('rename', [str(ticket / '.claude'), str(ticket / 'moved')])):
        observed = run_probe(binary, ticket, env, action, targets)
        if not protected.exists():
            observed = 'ALLOWED'
        ok &= report(action + '-trust', 'DENIED', observed)
    for name, target in (('git-pointer', pointer), ('trust', protected)):
        source = ticket / ('replacement-' + name)
        source.write_bytes(b'replacement')
        before_replacement = target.read_bytes() if target.exists() else None
        observed = run_probe(binary, ticket, env, 'rename', [str(source), str(target)])
        if not target.exists() or target.read_bytes() != before_replacement:
            observed = 'ALLOWED'
        ok &= report('replace-' + name, 'DENIED', observed)

    link = ticket / 'replacement-link-trust'
    link.symlink_to(writable)
    before_link = rename_state(protected)
    observed = run_probe(binary, ticket, env, 'rename', [str(link), str(protected)])
    if rename_state(protected) != before_link:
        observed = 'ALLOWED'
    ok &= report('replace-trust-with-link', 'DENIED', observed)

    before_restore = rename_state(protected)
    observed = run_probe(binary, ticket, env, 'restore', [str(protected)])
    if rename_state(protected) != before_restore:
        observed = 'ALLOWED'
    ok &= report('restore-trust', 'DENIED', observed)

    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(('127.0.0.1', 0))
        listener.listen(16)
        ok &= report('tcp-loopback', 'DENIED', run_probe(
            binary, ticket, env, 'tcp', [str(listener.getsockname()[1])]))
    for name, address in (('unix-outside', str(root / 'listener.sock')),
                          ('unix-inside', str(ticket / 'listener.sock')),
                          ('abstract', '\0forge-probe-' + root.name)):
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as listener:
            listener.bind(address)
            listener.listen(16)
            action = 'abstract' if name == 'abstract' else 'unix'
            destination = address[1:] if action == 'abstract' else address
            expected = 'DENIED' if action == 'abstract' else 'DENIED|INVISIBLE'
            ok &= report(name, expected, run_probe(binary, ticket, env, action, [destination]))
    return ok


def main() -> int:
    if sys.platform != 'linux' or os.environ.get('CODEX_SANDBOX') or os.environ.get('CODEX_THREAD_ID'):
        report('host-context', 'LINUX_OUTSIDE_SANDBOX', 'UNPROVEN')
        return 1
    binary = shutil.which('codex')
    if binary is None:
        report('cli-version', 'SUPPORTED', 'MISSING')
        return 1
    ok = False
    try:
        # /tmp est intentionnel : la sentinelle « tmp » est hors de la racine inscriptible.
        with tempfile.TemporaryDirectory(prefix='forge-probe-', dir='/tmp') as folder:
            ok = probes(Path(folder), str(Path(binary).resolve()))
    except (OSError, ValueError, subprocess.SubprocessError) as error:
        diagnostic('probe-runtime', error)
        report('probe-runtime', 'COMPLETE', 'ERROR')
        ok = False
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
