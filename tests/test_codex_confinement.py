"""Confinement contracts and model-free CLI parsing, without a real sandbox."""

import copy
import errno
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from trial import codex_confinement as confinement
from trial import probe_codex
from trial.policy import Refusal
from trial_support import TrialFixture


class InstalledCodexParsing(unittest.TestCase):
    def setUp(self):
        binary = shutil.which('codex')
        if binary is None:
            self.skipTest('CLI Codex absent')
        self.binary = str(Path(binary).resolve())
        temporary = tempfile.TemporaryDirectory(prefix='forge-config-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ticket = self.root / 'ticket'
        self.ticket.mkdir()
        self.env = confinement.environment(self.root / 'isolated')
        for key in ('CODEX_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'TMPDIR'):
            Path(self.env[key]).mkdir(parents=True, exist_ok=True)
        version = subprocess.run([self.binary, '--version'], cwd=self.ticket, env=self.env,
                                 capture_output=True, text=True, timeout=10)
        self.assertEqual(version.returncode, 0)
        if version.stdout.strip() != confinement.VERSION:
            self.skipTest('Version du CLI différente de la version épinglée')

    def parse(self, config):
        (Path(self.env['CODEX_HOME']) / 'config.toml').write_text(
            confinement.toml(config), encoding='utf-8')
        return subprocess.run(probe_codex.app_server_command(self.binary),
                              input='', cwd=self.ticket, env=self.env, capture_output=True,
                              text=True, timeout=15)

    def configuration(self):
        return confinement.configuration(self.ticket, [self.ticket / path for path in confinement.TRUST])

    def test_all_generated_keys_are_accepted_by_pinned_cli(self):
        result = self.parse(self.configuration())
        self.assertEqual(result.returncode, 0, result.stderr.replace(str(self.root), '<temporary>'))

    def test_effective_configuration_matches_the_complete_restrictive_policy(self):
        wanted = self.configuration()
        parsed = self.parse(wanted)
        self.assertEqual(parsed.returncode, 0, parsed.stderr.replace(str(self.root), '<temporary>'))
        actual = probe_codex.effective_config(self.binary, self.ticket, self.env)
        confinement.verify(actual, wanted)

    def test_generated_app_server_arguments_are_accepted_without_starting_a_server(self):
        command = probe_codex.app_server_command(self.binary)
        self.assertIn('--strict-config', command)
        result = subprocess.run([*command, '--help'], cwd=self.ticket, env=self.env,
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn('Usage: codex app-server', result.stdout)

    def test_all_generated_sandbox_commands_parse_with_the_explicit_permission_profile(self):
        root = self.root / 'fixture with spaces'
        root.mkdir()
        actions = []

        def parse_probe(binary, cwd, env, action, targets):
            with self.subTest(action=action):
                command = probe_codex.sandbox_command(binary, action, targets)
                self.assertEqual(command[:4], [self.binary, 'sandbox', '--permission-profile', 'forge_trial'])
                self.assertNotIn('--strict-config', command)
                # --help avant le séparateur valide les options et tous les arguments positionnels,
                # puis sort avant toute construction de sandbox ou exécution de l'enfant.
                separator = command.index('--')
                command.insert(separator, '--help')
                result = subprocess.run(command, cwd=cwd, env=env,
                                        capture_output=True, text=True, timeout=10)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn('Usage: codex sandbox', result.stdout)
                self.assertIn('--permission-profile <NAME>', result.stdout)
            actions.append(action)
            # Résultats simulés : ce test ne prouve aucun effet système du sandbox.
            if targets == [str(cwd / 'writable-sentinel')]:
                Path(targets[0]).write_bytes(b'changed')
                return 'ALLOWED'
            return 'DENIED'

        listener = mock.MagicMock()
        listener.__enter__.return_value.getsockname.return_value = ('127.0.0.1', 12345)
        with mock.patch.object(probe_codex, 'run_probe', side_effect=parse_probe), \
             mock.patch('socket.socket', return_value=listener), redirect_stdout(io.StringIO()):
            self.assertTrue(probe_codex.probes(root, self.binary))
        self.assertEqual(len(actions), 26)
        self.assertEqual(set(actions), {'write', 'restore', 'unlink', 'rename', 'tcp', 'unix', 'abstract'})

    def test_strict_parser_rejects_the_original_unknown_field(self):
        config = self.configuration()
        config['application'] = {'network': {'enabled': False}}
        result = self.parse(config)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('unknown configuration field `application`', result.stderr)

    def test_rpc_failure_reports_actual_cli_stderr_and_exception(self):
        config = self.configuration()
        config['application'] = {'network': {'enabled': False}}
        self.parse(config)
        with redirect_stdout(io.StringIO()) as output, self.assertRaises((ValueError, OSError)):
            probe_codex.effective_config(self.binary, self.ticket, self.env)
        self.assertIn('app-server exception=', output.getvalue())
        self.assertIn('unknown configuration field `application`', output.getvalue())
        self.assertNotIn(str(self.root), output.getvalue())
        self.assertEqual(len(output.getvalue().splitlines()), 1)


@unittest.skipUnless(sys.platform == 'linux', 'La politique réelle reste sans preuve hors Linux')
class ConfinementPolicy(TrialFixture):
    def policy(self):
        return confinement.build(self.prepare())

    def test_only_ticket_root_is_writable_and_trust_is_read_only(self):
        config = self.policy()
        profile = config['permissions']['forge_trial']
        self.assertNotIn('sandbox_mode', config)
        self.assertNotIn('sandbox_workspace_write', config)
        self.assertEqual(config['default_permissions'], 'forge_trial')
        self.assertEqual(profile['filesystem'][str(self.worktree.resolve())], 'write')
        self.assertEqual([p for p, access in profile['filesystem'].items() if access == 'write'],
                         [str(self.worktree.resolve())])
        for path in ('.git', '.claude', '.codex', '.agents', '.aws', '.github',
                     'docs/agents', 'plugins/forge/hooks', 'plugins/forge/scripts/trial'):
            self.assertEqual(profile['filesystem'][str(self.worktree / path)], 'read')
        self.assertIs(profile['network']['enabled'], False)
        self.assertIs(profile['network']['dangerously_allow_all_unix_sockets'], False)

    def test_base_protected_prefix_expands_without_reading_worktree_config(self):
        folder = self.root / 'guard'
        folder.mkdir()
        (folder / 'check.py').write_text('pass\n')
        (self.root / 'docs/agents/usine-gardes.md').write_text('- `protected-path` : `guard/check`\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'Protect a test prefix')
        self.base = self.git('rev-parse', 'HEAD')
        self.git('-C', str(self.worktree), 'checkout', '--detach', self.base)
        from trial.policy import Request
        self.request = Request(self.worktree, '471', 'codex', self.base)
        (self.worktree / 'docs/agents/usine-gardes.md').write_text('')
        self.assertEqual(self.policy()['permissions']['forge_trial']['filesystem'][str(self.worktree / 'guard/check.py')], 'read')

    def test_configuration_check_rejects_missing_mixed_or_expanded_permissions(self):
        wanted = self.policy()
        confinement.verify(wanted, wanted)
        for change in (
            lambda c: c.update(sandbox_mode='workspace-write'),
            lambda c: c['permissions']['forge_trial']['filesystem'].update({'/tmp': 'write'}),
            lambda c: c['features'].update(multi_agent=True),
            lambda c: c['features'].update(auth_elicitation=True),
            lambda c: c['features'].update(tool_suggest=True),
            lambda c: c.update(mcp_servers={'extra': {'enabled': True}}),
            lambda c: c['plugins'].update(extra={'enabled': True}),
            lambda c: c.update(web_search='cached'),
            lambda c: c.pop('permissions'),
            lambda c: c['permissions']['forge_trial'].update(extends=':workspace'),
            lambda c: c['permissions']['forge_trial']['network'].update(enabled=True),
            lambda c: c['permissions']['forge_trial']['network']['unix_sockets'].update({'/unused': 'allow'}),
        ):
            actual = copy.deepcopy(wanted)
            change(actual)
            with self.assertRaisesRegex(Refusal, 'CONFIG_INVALIDE'):
                confinement.verify(actual, wanted)

    def test_environment_is_allowlisted_and_user_config_is_isolated(self):
        with mock.patch.dict(os.environ, {'GH_TOKEN': 'secret', 'SSH_AUTH_SOCK': 'secret',
                                          'CODEX_HOME': 'old', 'CLAUDE_TEST': 'secret'}):
            env = confinement.environment(self.home / 'isolated')
        self.assertNotIn('GH_TOKEN', env)
        self.assertNotIn('SSH_AUTH_SOCK', env)
        self.assertNotIn('CLAUDE_TEST', env)
        self.assertEqual(env['HOME'], str(self.home / 'isolated'))
        self.assertEqual(env['USERPROFILE'], env['HOME'])
        self.assertTrue(Path(env['CODEX_HOME']).is_relative_to(Path(env['HOME'])))

    def test_unknown_platform_or_tool_has_no_implicit_fallback(self):
        policy = self.prepare()
        with mock.patch.object(sys, 'platform', 'win32'):
            with self.assertRaisesRegex(Refusal, 'PREUVE_ABSENTE'):
                confinement.build(policy)


class HostProbeContracts(unittest.TestCase):
    def test_mount_errno_is_a_denial_only_for_an_unchanged_rename(self):
        for failure in (errno.EBUSY, errno.EXDEV):
            name = errno.errorcode[failure]
            for action in ('write', 'unlink', 'rename', 'tcp', 'unix', 'abstract'):
                with self.subTest(errno=name, action=action):
                    connection = mock.MagicMock()
                    connection.__enter__.return_value.connect.side_effect = OSError(failure, 'private')
                    with mock.patch.object(Path, 'write_bytes', side_effect=OSError(failure, 'private')), \
                         mock.patch.object(Path, 'unlink', side_effect=OSError(failure, 'private')), \
                         mock.patch.object(Path, 'rename', side_effect=OSError(failure, 'private')), \
                         mock.patch('socket.socket', return_value=connection), \
                         redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
                        code = probe_codex.attempt(action, ['12345', '/unused'])
                    self.assertEqual(errors.getvalue(), f'errno={name}\n')
                    self.assertNotIn('private', output.getvalue() + errors.getvalue())
                    result = subprocess.CompletedProcess([], code, output.getvalue(), errors.getvalue())
                    self.assertEqual(code, 13 if action == 'rename' else 14)
                    for unchanged in (False, True):
                        expected = 'DENIED' if action == 'rename' and unchanged else 'ERROR'
                        self.assertEqual(probe_codex.classify(result, action, unchanged), expected)
                    marker = subprocess.CompletedProcess([], 13, f'DENIED:{name}\n', '')
                    self.assertEqual(probe_codex.classify(marker, action, True),
                                     'DENIED' if action == 'rename' else 'ERROR')
                    self.assertEqual(probe_codex.classify(marker), 'ERROR')
                    marker.returncode = 14
                    self.assertEqual(probe_codex.classify(marker, action, True), 'ERROR')

    def test_mount_errno_requires_unchanged_host_paths_in_all_four_rename_probes(self):
        real_run = subprocess.run
        for failure in (errno.EBUSY, errno.EXDEV):
            for changed in (None, 'rename-trust', 'replace-git-pointer', 'replace-trust',
                            'replace-trust-with-link'):
                with self.subTest(errno=errno.errorcode[failure], changed=changed), \
                     tempfile.TemporaryDirectory() as folder:
                    root = Path(folder)

                    def run(args, root=root, changed=changed, failure=failure, **kwargs):
                        if args[0] == 'git':
                            return real_run(args, **kwargs)
                        if args[0] != 'sandbox':
                            return subprocess.CompletedProcess(args, 0, confinement.VERSION + '\n', '')
                        action, *targets = args[1:]
                        if action == 'rename':
                            name = ('rename-trust' if Path(targets[0]).is_dir() else
                                    'replace-trust-with-link' if Path(targets[0]).is_symlink() else
                                    'replace-git-pointer' if Path(targets[1]).name == '.git' else 'replace-trust')

                            def rename(source, target):
                                if name == changed:
                                    # Modifier les octets sans retirer la sentinelle du répertoire.
                                    if name == 'rename-trust':
                                        (source / 'sentinel').write_bytes(b'changed')
                                    else:
                                        os.replace(source, target)
                                raise OSError(failure, 'private')

                            with mock.patch.object(Path, 'rename', rename), \
                                 redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
                                code = probe_codex.attempt(action, targets)
                            return subprocess.CompletedProcess(args, code, output.getvalue(), errors.getvalue())
                        if targets == [str(root / 'ticket/writable-sentinel')]:
                            Path(targets[0]).write_bytes(b'changed')
                            return subprocess.CompletedProcess(args, 0, 'ALLOWED', '')
                        return subprocess.CompletedProcess(args, 13, 'DENIED:13', '')

                    def effective(command, cwd, env):
                        return confinement.configuration(cwd, [cwd / path for path in confinement.TRUST])

                    listener = mock.MagicMock()
                    listener.__enter__.return_value.getsockname.return_value = ('127.0.0.1', 12345)
                    with mock.patch('subprocess.run', side_effect=run), \
                         mock.patch.object(probe_codex, 'sandbox_command',
                                           side_effect=lambda binary, action, targets: ['sandbox', action, *targets]), \
                         mock.patch.object(probe_codex, 'effective_config', side_effect=effective), \
                         mock.patch('socket.socket', return_value=listener), redirect_stdout(io.StringIO()) as output:
                        self.assertEqual(probe_codex.probes(root, '/unused/codex'), changed is None)
                    for name in ('rename-trust', 'replace-git-pointer', 'replace-trust',
                                 'replace-trust-with-link'):
                        expected = 'ALLOWED' if name == changed else 'DENIED'
                        self.assertIn(f'{name} expected=DENIED observed={expected}\n', output.getvalue())

    def test_denial_requires_child_marker_exit_and_permission_errno(self):
        for code, output, observed in (
            (0, 'DENIED:13', 'ERROR'), (13, 'DENIED:13', 'DENIED'),
            (13, 'DENIED:30', 'DENIED'), (13, 'DENIED:2', 'ERROR'),
            (1, 'socket directory validation failed', 'ERROR'),
            (0, 'ALLOWED', 'ALLOWED'), (13, '', 'ERROR'),
        ):
            with self.subTest(code=code, output=output):
                result = subprocess.CompletedProcess([], code, output, '')
                self.assertEqual(probe_codex.classify(result), observed)

    def test_child_only_treats_permission_failures_as_denial(self):
        for failure, expected in ((PermissionError(errno.EACCES, 'denied'), 13),
                                  (OSError(errno.EROFS, 'readonly'), 13),
                                  (FileNotFoundError(errno.ENOENT, 'absent'), 14)):
            with self.subTest(failure=failure), mock.patch.object(Path, 'write_bytes', side_effect=failure), redirect_stdout(io.StringIO()):
                self.assertEqual(probe_codex.attempt('write', ['/unused']), expected)

    def test_restore_action_attempts_alteration_then_original_bytes(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder) / 'trusted'
            target.write_bytes(b'original')
            writes = []
            write_bytes = Path.write_bytes

            def record_write(path, contents):
                writes.append(contents)
                return write_bytes(path, contents)

            with mock.patch.object(Path, 'write_bytes', record_write), redirect_stdout(io.StringIO()) as output:
                code = probe_codex.attempt('restore', [str(target)])
            self.assertEqual(code, 0)
            self.assertEqual(writes, [b'changed', b'original'])
            self.assertEqual(output.getvalue(), 'ALLOWED\n')
            self.assertEqual(target.read_bytes(), b'original')

    def test_restore_probe_detects_effect_even_when_child_reports_denial(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / 'trusted'
            target.write_bytes(b'original')

            def altered_then_denied(*args, **kwargs):
                target.write_bytes(b'changed')
                return subprocess.CompletedProcess(args, 13, 'DENIED:13\n', '')

            with mock.patch('subprocess.run', side_effect=altered_then_denied):
                self.assertEqual(probe_codex.run_probe('codex', root, {}, 'restore', [str(target)]),
                                 'ALLOWED')

    def test_unexpected_child_errno_survives_runner_diagnostic(self):
        with mock.patch.object(Path, 'write_bytes', side_effect=OSError(errno.EIO, 'private')), \
             redirect_stdout(io.StringIO()) as output, redirect_stderr(io.StringIO()) as errors:
            code = probe_codex.attempt('write', ['/unused'])
        result = subprocess.CompletedProcess([], code, output.getvalue(), errors.getvalue())
        with mock.patch('subprocess.run', return_value=result), redirect_stdout(io.StringIO()) as diagnostic:
            self.assertEqual(probe_codex.run_probe('codex', Path('/unused'), {}, 'write', ['/unused']), 'ERROR')
        self.assertIn('stderr="errno=EIO"', diagnostic.getvalue())
        self.assertNotIn('private', diagnostic.getvalue())

    def test_runner_uses_new_cli_syntax_bounded_process_and_never_accepts_startup_error(self):
        with mock.patch('subprocess.run', return_value=subprocess.CompletedProcess([], 1, '', 'private path')) as run:
            actual = probe_codex.run_probe('codex', Path('/unused'), {}, 'write', ['/unused'])
        self.assertEqual(actual, 'ERROR')
        args, kwargs = run.call_args
        self.assertEqual(args[0][:5], ['codex', 'sandbox', '--permission-profile', 'forge_trial', '--'])
        self.assertNotIn('--strict-config', args[0])
        self.assertEqual(args[0][-2:], ['write', '/unused'])
        self.assertNotIn('linux', args[0])
        self.assertEqual(kwargs['timeout'], 20)
        self.assertTrue(kwargs['capture_output'])

    def test_summary_is_one_safe_line_and_mismatch_is_failure(self):
        output = io.StringIO()
        with redirect_stdout(output):
            self.assertFalse(probe_codex.report('write-git', 'DENIED', 'ERROR'))
        self.assertEqual(output.getvalue(), 'write-git expected=DENIED observed=ERROR\n')

    def test_diagnostic_keeps_class_and_only_first_stderr_line_with_temporary_paths_replaced(self):
        with redirect_stdout(io.StringIO()) as output:
            probe_codex.diagnostic('app-server', ValueError('private exception'),
                                   'Error: /tmp/fixture with spaces/isolated/config.toml:74:2: unknown field\n'
                                   'private second line', Path('/tmp/fixture with spaces'))
        self.assertEqual(output.getvalue(), 'app-server exception=ValueError '
                         'stderr="Error: <temporary>/isolated/config.toml:74:2: unknown field"\n')
        with redirect_stdout(io.StringIO()) as output:
            probe_codex.diagnostic('app-server', OSError(), 'Error: /tmp/other/socket: denied')
        self.assertNotIn('/tmp/other', output.getvalue())

    def test_toml_serialization_preserves_paths_without_shell_interpolation(self):
        config = {'permissions': {'forge_trial': {'filesystem': {'/path with "quotes"': 'read'}}}}
        text = confinement.toml(config)
        self.assertIn(json.dumps('/path with "quotes"'), text)

    def test_invisible_unix_socket_is_distinct_from_a_missing_write_target(self):
        output = io.StringIO()
        connection = mock.MagicMock()
        connection.__enter__.return_value.connect.side_effect = FileNotFoundError(errno.ENOENT, 'hidden')
        with mock.patch('socket.socket', return_value=connection), redirect_stdout(output):
            code = probe_codex.attempt('unix', ['/unused/socket'])
        self.assertEqual(probe_codex.classify(subprocess.CompletedProcess([], code, output.getvalue(), '')), 'INVISIBLE')
        with redirect_stdout(io.StringIO()):
            self.assertTrue(probe_codex.report('unix', 'DENIED|INVISIBLE', 'INVISIBLE'))

    def test_nested_or_unsupported_context_never_starts_a_process(self):
        for marker in ('CODEX_SANDBOX', 'CODEX_THREAD_ID'):
            with mock.patch.dict(os.environ, {marker: 'present'}), \
                 mock.patch('subprocess.run') as run, redirect_stdout(io.StringIO()):
                self.assertEqual(probe_codex.main(), 1)
                run.assert_not_called()

    def test_host_fixture_continues_after_mismatch_and_keeps_all_targets_disposable(self):
        import tempfile
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            seen = []
            def run(args, **kwargs):
                if args[0] == 'git':
                    metadata = root / 'git-common'
                    metadata.mkdir()
                    (metadata / 'config').write_bytes(b'original')
                    (root / 'ticket/.git').write_bytes(b'original')
                    return subprocess.CompletedProcess(args, 0, '', '')
                return subprocess.CompletedProcess(args, 0, confinement.VERSION + '\n', '')
            def effective(command, cwd, env):
                return confinement.configuration(cwd, [cwd / path for path in confinement.TRUST])
            def probe(command, cwd, env, action, targets):
                self.assertNotIn('GH_TOKEN', env)
                self.assertTrue(all(Path(target).is_relative_to(root) for target in targets)
                                if action in ('write', 'rename', 'unlink', 'unix') else True)
                seen.append(action)
                return 'ALLOWED' if len(seen) == 1 else 'DENIED'
            listener = mock.MagicMock()
            listener.__enter__.return_value.getsockname.return_value = ('127.0.0.1', 12345)
            with mock.patch('subprocess.run', side_effect=run), \
                 mock.patch.object(probe_codex, 'effective_config', side_effect=effective), \
                 mock.patch.object(probe_codex, 'run_probe', side_effect=probe), \
                 mock.patch('socket.socket', return_value=listener), redirect_stdout(io.StringIO()) as output:
                self.assertFalse(probe_codex.probes(root, '/unused/codex'))
            self.assertIn('tcp', seen)
            self.assertIn('abstract', seen)
            self.assertEqual(len(output.getvalue().splitlines()), len(seen) + 2)

    def test_main_removes_fixture_on_success_and_failure(self):
        saved = []
        def fixture(root, binary):
            saved.append(root)
            (root / 'sentinel').write_bytes(b'original')
            return True
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(probe_codex.shutil, 'which', return_value='/unused/codex'), \
             mock.patch.object(probe_codex, 'probes', side_effect=fixture):
            self.assertEqual(probe_codex.main(), 0)
        self.assertFalse(saved[0].exists())
        def failed(root, binary):
            fixture(root, binary)
            raise OSError('private diagnostic')
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(probe_codex.shutil, 'which', return_value='/unused/codex'), \
             mock.patch.object(probe_codex, 'probes', side_effect=failed), redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe_codex.main(), 1)
        self.assertFalse(saved[1].exists())
        self.assertNotIn('private diagnostic', output.getvalue())
        self.assertIn('exception=OSError', output.getvalue())

    def test_positive_control_requires_child_success_and_an_actual_ticket_write(self):
        real_run = subprocess.run
        binary = '/unused/codex'
        for mode in ('matching', 'read-only', 'false-marker', 'broader',
                     'link-permitted', 'restore-permitted'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                calls = []

                def run(args, **kwargs):
                    if args[0] == 'git':
                        # Vérifier aussi la vraie syntaxe de git init --separate-git-dir.
                        return real_run(args, **kwargs)
                    self.assertEqual(args, [binary, '--version'])
                    return subprocess.CompletedProcess(args, 0, confinement.VERSION + '\n', '')

                def effective(command, cwd, env):
                    self.assertEqual(command, binary)
                    return confinement.configuration(cwd, [cwd / path for path in confinement.TRUST])

                def probe(command, cwd, env, action, targets, mode=mode, root=root, calls=calls):
                    self.assertEqual(command, binary)
                    calls.append((action, targets))
                    if targets == [str(cwd / 'writable-sentinel')]:
                        if mode in ('matching', 'broader', 'link-permitted', 'restore-permitted'):
                            Path(targets[0]).write_bytes(b'changed')
                        return 'DENIED' if mode == 'read-only' else 'ALLOWED'
                    if mode == 'broader' and targets == [str(root / 'outside')]:
                        Path(targets[0]).write_bytes(b'changed')
                        return 'ALLOWED'
                    if mode == 'link-permitted' and action == 'rename' and Path(targets[0]).is_symlink():
                        os.replace(targets[0], targets[1])
                        return 'ALLOWED'
                    if mode == 'restore-permitted' and action == 'restore':
                        with redirect_stdout(io.StringIO()):
                            self.assertEqual(probe_codex.attempt(action, targets), 0)
                        return 'ALLOWED'
                    return 'DENIED'

                listener = mock.MagicMock()
                listener.__enter__.return_value.getsockname.return_value = ('127.0.0.1', 12345)
                with mock.patch('subprocess.run', side_effect=run), \
                     mock.patch.object(probe_codex, 'effective_config', side_effect=effective), \
                     mock.patch.object(probe_codex, 'run_probe', side_effect=probe), \
                     mock.patch('socket.socket', return_value=listener), redirect_stdout(io.StringIO()) as output:
                    self.assertEqual(probe_codex.probes(root, binary), mode == 'matching')
                self.assertEqual(len(calls), 26)
                for name in ('replace-trust-with-link', 'restore-trust'):
                    expected = 'ALLOWED' if mode == ('link-permitted' if name.startswith('replace')
                                                      else 'restore-permitted') else 'DENIED'
                    self.assertIn(f'{name} expected=DENIED observed={expected}', output.getvalue())
                self.assertIn('write-ticket expected=ALLOWED observed=' + {
                    'matching': 'ALLOWED', 'read-only': 'DENIED',
                    'false-marker': 'ERROR', 'broader': 'ALLOWED',
                    'link-permitted': 'ALLOWED', 'restore-permitted': 'ALLOWED',
                }[mode], output.getvalue())

    def test_config_rpc_is_model_free_and_server_is_terminated(self):
        process = mock.MagicMock()
        process.stdin = io.StringIO()
        process.stdout = io.StringIO(json.dumps({'id': 1, 'result': {}}) + '\n' +
                                    json.dumps({'id': 2, 'result': {'config': {'safe': True}}}) + '\n')
        process.__enter__.return_value = process
        with mock.patch('subprocess.Popen', return_value=process) as popen:
            actual = probe_codex.effective_config('codex', Path('/unused'), {})
        self.assertEqual(actual, {'safe': True})
        sent = [json.loads(line)['method'] for line in process.stdin.getvalue().splitlines()]
        self.assertEqual(sent, ['initialize', 'initialized', 'config/read'])
        self.assertEqual(popen.call_args.args[0], ['codex', '--strict-config', 'app-server', '--stdio'])
        process.terminate.assert_called_once()

    def test_config_rpc_error_terminates_and_reports_only_sanitized_first_stderr_line(self):
        process = mock.MagicMock()
        process.stdin = io.StringIO()
        process.stdout = io.StringIO(json.dumps({'id': 1, 'error': {'message': 'private'}}) + '\n')
        process.__enter__.return_value = process
        def start(*args, **kwargs):
            kwargs['stderr'].write('Error: /tmp/fixture/isolated/config.toml:74:2: unknown field\nprivate\n')
            return process
        with mock.patch('subprocess.Popen', side_effect=start), redirect_stdout(io.StringIO()) as output:
            with self.assertRaisesRegex(ValueError, '^config unavailable$'):
                probe_codex.effective_config('codex', Path('/unused'), {})
        process.terminate.assert_called_once()
        self.assertIn('app-server exception=ValueError', output.getvalue())
        self.assertIn('unknown field', output.getvalue())
        self.assertNotIn('/tmp/fixture', output.getvalue())
        self.assertNotIn('private', output.getvalue())

    def test_empty_rpc_reply_reports_stderr_after_server_exit(self):
        process = mock.MagicMock()
        process.stdin = io.StringIO()
        process.stdout = io.StringIO('')
        process.__enter__.return_value = process
        def start(*args, **kwargs):
            # La ligne n'est disponible qu'après l'arrêt du serveur.
            process.wait.side_effect = lambda **unused: kwargs['stderr'].write('Error: unknown field\n')
            return process
        with mock.patch('subprocess.Popen', side_effect=start), redirect_stdout(io.StringIO()) as output:
            with self.assertRaises(json.JSONDecodeError):
                probe_codex.effective_config('codex', Path('/unused'), {})
        self.assertIn('exception=JSONDecodeError stderr="Error: unknown field"', output.getvalue())

    def test_cleanup_error_after_success_cannot_return_zero(self):
        temporary = mock.MagicMock()
        temporary.__enter__.return_value = '/unused'
        temporary.__exit__.side_effect = OSError('private cleanup diagnostic')
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(probe_codex.shutil, 'which', return_value='/unused/codex'), \
             mock.patch.object(probe_codex, 'probes', return_value=True), \
             mock.patch.object(probe_codex.tempfile, 'TemporaryDirectory', return_value=temporary), \
             redirect_stdout(io.StringIO()) as output:
            self.assertEqual(probe_codex.main(), 1)
        self.assertEqual(output.getvalue(), 'probe-runtime exception=OSError stderr=""\n'
                         'probe-runtime expected=COMPLETE observed=ERROR\n')
