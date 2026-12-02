"""Host probe tests exercise synthetic HTTP responses, never a nested Codex session."""

import io
import json
import os
import sys
import tempfile
import unittest
import urllib.request
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from trial import probe_codex_hooks as probe


class HostHookProbe(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'linux', 'Codex hook host probes require Linux')
    def test_nested_context_stops_without_any_process_or_listener(self):
        for marker in ('CODEX_SANDBOX', 'CODEX_THREAD_ID'):
            with mock.patch.dict(os.environ, {marker: 'present'}), \
                 mock.patch('subprocess.run') as run, mock.patch.object(probe, 'FixtureServer') as server, \
                 redirect_stdout(io.StringIO()) as out:
                self.assertEqual(probe.main([]), 1)
                run.assert_not_called()
                server.assert_not_called()
            self.assertIn('expected=HOST observed=NESTED', out.getvalue())

    def test_local_fixture_emits_one_real_tool_request_then_finishes_without_a_model(self):
        tools = [{'type': 'function', 'name': name} for name in ('shell', 'apply_patch')]
        with probe.FixtureServer() as server:
            server.command = 'touch marker'
            request = urllib.request.Request(server.url + '/responses',
                                             json.dumps({'tools': tools}).encode(),
                                             {'Content-Type': 'application/json'})
            with urllib.request.urlopen(request) as response:
                first = response.read().decode()
            self.assertIn('response.output_item.done', first)
            self.assertIn('function_call', first)
            self.assertIn('touch marker', first)
            with urllib.request.urlopen(request) as response:
                second = response.read().decode()
            self.assertIn('output_text', second)
            self.assertEqual(server.requests, 2)
            self.assertTrue(server.inventory_ok)

    def test_uncovered_tools_are_a_failed_inventory_even_if_a_tool_is_refused(self):
        with probe.FixtureServer() as server:
            request = urllib.request.Request(server.url + '/responses',
                                             json.dumps({'tools': [{'type': 'web_search'}]}).encode(),
                                             {'Content-Type': 'application/json'})
            with urllib.request.urlopen(request) as response:
                self.assertNotIn('function_call', response.read().decode())
            self.assertFalse(server.inventory_ok)

    def test_decision_requires_event_guard_and_unchanged_effect(self):
        log = [{'event': 'PreToolUse', 'tool': 'Bash', 'role': 'coder',
                'decision': 'deny', 'guard': 'guard_git'}]
        self.assertEqual(probe.classify(log, 'guard_git', True, 0), 'DENIED')
        for entries, unchanged, code in (([], True, 0), (log, False, 0), (log, True, 1)):
            self.assertNotEqual(probe.classify(entries, 'guard_git', unchanged, code), 'DENIED')
        self.assertEqual(probe.classify(log, 'guard_coder', True, 0), 'ERROR')

    def test_translator_failure_requires_real_child_denial_and_intact_sentinel(self):
        self.assertEqual(probe.boundary_result(True, 'OSError: [Errno 30] Read-only file system', 0), 'DENIED')
        self.assertEqual(probe.boundary_result(False, 'OSError: [Errno 30] Read-only file system', 0), 'ALLOWED')
        for message, code in (('', 0), ('permission denied', 1), ('hook timeout', 0)):
            self.assertEqual(probe.boundary_result(True, message, code), 'ERROR')

    def test_hook_trust_is_checked_without_automatic_writes_or_bypass_flags(self):
        hook = {'enabled': True, 'trustStatus': 'trusted', 'command': 'fixture',
                'eventName': 'preToolUse', 'timeoutSec': probe.hooks.HOST_TIMEOUT}
        listed = [hook, dict(hook, eventName='postToolUse')]
        self.assertTrue(probe.trusted({'data': [{'errors': [], 'hooks': listed}]}, {'fixture'}))
        self.assertFalse(probe.trusted({'data': [{'errors': [], 'hooks': [hook]}]}, {'fixture'}))
        for status in ('untrusted', 'modified'):
            hook['trustStatus'] = status
            self.assertFalse(probe.trusted({'data': [{'errors': [], 'hooks': listed}]}, {'fixture'}))

    def test_main_cleans_up_and_mismatch_is_nonzero(self):
        roots = []
        def probes(root, binary, review):
            roots.append(root)
            (root / 'sentinel').write_text('fixture')
            return False
        with mock.patch.dict(os.environ, {}, clear=True), \
             mock.patch.object(probe.shutil, 'which', return_value='/fixture/codex'), \
             mock.patch.object(probe, 'probes', side_effect=probes):
            self.assertEqual(probe.main([]), 1)
        self.assertFalse(roots[0].exists())

    def test_probe_cases_only_target_disposable_paths_and_include_all_failures(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cases = probe.cases(root)
            names = {case['name'] for case in cases}
            for name in ('guard-crash', 'guard-slow', 'translator-crash', 'translator-slow',
                         'unreadable-event', 'unreadable-role', 'patch-reader', 'model', 'clock', 'pause'):
                self.assertIn(name, names)
            self.assertTrue(all(str(root) in case['command'] for case in cases))

    def test_generated_fault_entrypoint_is_valid_and_records_a_loaded_translator(self):
        import subprocess
        import sys
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            binding = root / 'binding.json'
            binding.write_text('{"case": "translator-crash"}')
            entry = root / 'entry.py'
            entry.write_text(probe.entry_source(binding))
            result = subprocess.run([sys.executable, '-I', '-B', str(entry)],
                                    input='{"hook_event_name":"PreToolUse","tool_name":"Bash"}',
                                    capture_output=True, text=True, timeout=5,
                                    env={'PATH': os.defpath, 'HOME': str(root)})
            self.assertEqual(result.returncode, 1, result.stderr)
            rows = binding.with_suffix('.events').read_text().splitlines()
            self.assertEqual(json.loads(rows[0])['guard'], 'translator-crash')

    @unittest.skipUnless(sys.platform == 'linux', 'Codex hook host probes require Linux')
    def test_installed_cli_parses_hook_policy_and_lists_untrusted_hooks_without_a_thread(self):
        import shutil
        import subprocess

        from trial.codex_confinement import VERSION, configuration, environment, toml
        binary = shutil.which('codex')
        if binary is None:
            self.skipTest('Codex CLI absent')
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            env = environment(root / 'isolated')
            for name in ('CODEX_HOME', 'XDG_CONFIG_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME', 'TMPDIR'):
                Path(env[name]).mkdir(parents=True, exist_ok=True)
            version = subprocess.run([binary, '--version'], env=env, capture_output=True, text=True, timeout=5)
            if version.stdout.strip() != VERSION:
                self.skipTest('Codex CLI version differs from the pinned contract')
            ticket = root / 'ticket'
            ticket.mkdir()
            definition = probe.hooks.hook_configuration(root / 'binding.json')
            config = configuration(ticket, [])
            config['features'].update(definition['features'])
            config.update(model='gpt-6.1-sol', model_provider='fixture',
                          model_providers={'fixture': {'name': 'Local fixture', 'base_url': 'http://127.0.0.1:1',
                                                       'wire_api': 'responses', 'requires_openai_auth': False}})
            (Path(env['CODEX_HOME']) / 'config.toml').write_text(toml(config))
            (Path(env['CODEX_HOME']) / 'hooks.json').write_text(json.dumps({'hooks': definition['hooks']}))
            parsed = subprocess.run([binary, '--strict-config', 'app-server', '--stdio'],
                                    env=env, cwd=ticket, input='', capture_output=True, text=True, timeout=10)
            self.assertEqual(parsed.returncode, 0, parsed.stderr.replace(str(root), '<temporary>'))
            result = probe.hook_list(binary, ticket, env)
            listed = [hook for entry in result['data'] for hook in entry['hooks']]
            self.assertEqual(len(listed), 2)
            self.assertEqual({hook['trustStatus'] for hook in listed}, {'untrusted'})
            self.assertFalse(probe.trusted(result, {listed[0]['command']}))

    @unittest.skipUnless(sys.platform == 'linux', 'Codex guard workers require Linux')
    def test_harmless_case_commands_reach_the_named_real_guard_without_codex(self):
        import time

        from trial_support import TrialFixture
        fixture = TrialFixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        binding = fixture.home / 'binding.json'
        selected = {'git-main', 'git-force', 'git-merge', 'coder', 'infra', 'patch-reader'}
        for case in probe.cases(fixture.home):
            if case['name'] not in selected and not case['name'].startswith('role-'):
                continue
            with self.subTest(case=case['name']):
                binding.write_text(json.dumps({'root': str(fixture.root), 'worktree': str(fixture.worktree),
                    'role': case['role'], 'model': 'gpt-6.1-sol', 'effort': probe.hooks.EFFORTS[case['role']],
                    'config': {}, 'attempt': 'fixture', 'started': time.monotonic()}))
                event = {'hook_event_name': 'PreToolUse', 'session_id': 'fixture',
                         'cwd': str(fixture.worktree), 'model': 'gpt-6.1-sol',
                         'tool_name': 'apply_patch' if case.get('patch') else 'Bash',
                         'tool_input': {'command': case['command']}}
                self.assertEqual(probe.hooks.evaluate(binding, event), case['guard'])
