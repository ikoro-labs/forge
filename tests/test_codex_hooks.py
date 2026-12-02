"""Codex translation uses trusted roles and treats every unreadable result as denial."""

import copy
import io
import json
import subprocess
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

import support  # noqa: F401
from trial import codex_hooks as hooks
from trial.policy import Refusal


class Translation(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.ticket = self.root / 'ticket'
        self.ticket.mkdir()
        self.binding = {
            'role': 'coder', 'root': str(self.root), 'worktree': str(self.ticket),
            'model': 'gpt-6.1-sol', 'effort': 'high', 'started': time.monotonic(),
            'config': {}, 'attempt': 'fixture',
        }
        self.path = self.root / 'binding.json'
        self.save()
        self.event = {'hook_event_name': 'PreToolUse', 'session_id': 'session',
                      'tool_use_id': 'call', 'cwd': str(self.ticket), 'model': 'gpt-6.1-sol',
                      'tool_name': 'Bash', 'tool_input': {'command': 'git push origin main'}}

    def save(self):
        self.path.write_text(json.dumps(self.binding), encoding='utf-8')

    def decide(self, event=None):
        return hooks.evaluate(self.path, self.event if event is None else event)

    def test_launcher_role_overrides_event_claims_for_every_role(self):
        for role in hooks.ROLES:
            with self.subTest(role=role):
                self.binding['role'] = role
                self.binding['effort'] = hooks.EFFORTS[role]
                self.save()
                self.event.update(agent_type='unrestricted', agent_id=None)
                with mock.patch.object(hooks, 'run_guard', return_value=None) as run:
                    self.assertIsNone(self.decide())
                translated = run.call_args.args[1]
                self.assertEqual(translated['agent_type'], 'forge:' + role)
                self.assertEqual(translated['agent_id'], 'fixture')

    def test_bad_payload_role_binding_or_directory_refuses(self):
        for value in (None, [], {}, {'tool_input': []}, {'hook_event_name': 'Stop'}):
            with self.subTest(value=value):
                self.assertIsNotNone(self.decide(value if value is not None else []))
        for key, value in (('role', None), ('role', 'unknown'), ('model', ''),
                           ('effort', 'invalid'), ('started', float('nan')), ('config', [])):
            with self.subTest(key=key, value=value):
                original = copy.deepcopy(self.binding)
                self.binding[key] = value
                self.save()
                self.assertIsNotNone(self.decide())
                self.binding = original
        self.save()
        self.event['cwd'] = str(self.root)
        self.assertIsNotNone(self.decide())
        self.path.unlink()
        self.assertIsNotNone(self.decide())

    def test_binding_inside_ticket_is_not_an_authority(self):
        path = self.ticket / 'binding.json'
        path.write_text(json.dumps(self.binding))
        self.assertIsNotNone(hooks.evaluate(path, self.event))

    def test_model_clock_and_control_root_pause_refuse_before_guards(self):
        self.event['model'] = 'other'
        self.assertEqual(self.decide(), 'guard_coder_model')
        self.event['model'] = self.binding['model']
        self.binding['config'] = {'agent-clock': ['1 | 2']}
        self.binding['started'] -= 121
        self.save()
        self.assertEqual(self.decide(), 'guard_agent_clock')
        self.binding['started'] = time.monotonic()
        self.save()
        (self.root / '.claude').mkdir()
        (self.root / '.claude/PAUSED').symlink_to(self.root / 'missing')
        self.assertEqual(self.decide(), 'guard_pause')

    def test_shell_guard_set_and_unknown_tools_are_closed(self):
        with mock.patch.object(hooks, 'run_guard', return_value=None) as run:
            self.assertIsNone(self.decide())
        self.assertEqual([call.args[0] for call in run.call_args_list],
                         ['guard_git', 'guard_infra', 'guard_coder', 'guard_readonly'])
        for tool in ('write_stdin', 'spawn_agent', 'mcp__test__write', 'web_search', 'unknown'):
            with self.subTest(tool=tool):
                self.event['tool_name'] = tool
                self.assertEqual(self.decide(), 'uncovered_tool')

    def test_patch_old_new_and_multiple_paths_reach_write_guards(self):
        self.event['tool_name'] = 'apply_patch'
        self.event['tool_input']['command'] = (
            '*** Begin Patch\n*** Update File: old\n*** Move to: moved\n@@\n-a\n+b\n'
            '*** Add File: other\n+hello\n*** Delete File: gone\n*** End Patch')
        with mock.patch.object(hooks, 'run_guard', return_value=None) as run:
            self.assertIsNone(self.decide())
        paths = {call.args[1]['tool_input']['file_path'] for call in run.call_args_list}
        self.assertEqual(paths, {str(self.ticket / name) for name in ('old', 'moved', 'other', 'gone')})
        self.assertEqual({call.args[0] for call in run.call_args_list}, {'guard_coder', 'guard_readonly'})
        for patch in ('nonsense', '*** Begin Patch\n*** End Patch',
                      '*** Begin Patch\n*** Add File: ../outside\n+x\n*** End Patch'):
            self.event['tool_input']['command'] = patch
            self.assertIsNotNone(self.decide())

    def test_protected_patch_paths_refuse_without_worker(self):
        self.event['tool_name'] = 'apply_patch'
        for path in ('plugins/forge/hooks/new.py', '.git/config', '.codex/config.toml'):
            self.event['tool_input']['command'] = f'*** Begin Patch\n*** Add File: {path}\n+x\n*** End Patch'
            with mock.patch.object(hooks, 'run_guard') as run:
                self.assertIsNotNone(self.decide())
                run.assert_not_called()

    def test_worker_crash_timeout_invalid_output_and_ask_all_deny(self):
        for result in (subprocess.CompletedProcess([], 1, '', 'secret'),
                       subprocess.CompletedProcess([], 0, 'not json', ''),
                       subprocess.CompletedProcess([], 0, '{"decision":"ask"}', ''),
                       subprocess.TimeoutExpired('secret', 1), OSError('secret')):
            with self.subTest(result=type(result).__name__):
                options = {'side_effect': result} if isinstance(result, Exception) else {'return_value': result}
                with mock.patch.object(hooks, '_execute', **options):
                    self.assertEqual(hooks.run_guard('guard_git', self.event, self.binding), 'guard_git')
        self.assertLess(hooks.GUARD_TIMEOUT * 4 + 2, hooks.HOST_TIMEOUT)

    def test_entrypoint_explicit_denial_is_safe_and_journal_failure_denies(self):
        with mock.patch.object(hooks, 'evaluate', return_value='guard_git'), \
             mock.patch('sys.stdin', io.StringIO(json.dumps(self.event))), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(hooks.main([str(self.path)]), 0)
        value = json.loads(out.getvalue())['hookSpecificOutput']
        self.assertEqual(value['permissionDecision'], 'deny')
        self.assertEqual(value['permissionDecisionReason'], 'forge: guard_git')
        log = json.loads(self.path.with_suffix('.events').read_text().splitlines()[0])
        self.assertEqual(set(log), {'event', 'tool', 'role', 'decision', 'guard'})
        self.assertNotIn('command', json.dumps(log))
        with mock.patch.object(hooks, 'evaluate', return_value=None), \
             mock.patch.object(Path, 'open', side_effect=OSError('secret')), \
             mock.patch('sys.stdin', io.StringIO(json.dumps(self.event))), redirect_stdout(io.StringIO()) as out:
            self.assertEqual(hooks.main([str(self.path)]), 0)
        self.assertIn('deny', out.getvalue())
        self.assertNotIn('secret', out.getvalue())

    def test_hook_definition_covers_all_tools_and_does_not_bypass_trust(self):
        config = hooks.hook_configuration(self.path)
        self.assertEqual(config['features'], {'hooks': True, 'unified_exec': False})
        definition = config['hooks']['PreToolUse'][0]
        self.assertNotIn('matcher', definition)
        command = definition['hooks'][0]['command']
        self.assertIn('codex_hooks.py', command)
        self.assertNotIn('dangerously', command)
        self.assertNotIn('onFailure', json.dumps(config))

    def test_tool_inventory_is_exact_and_rejects_hosted_or_interactive_tools(self):
        allowed = [{'type': 'function', 'name': name} for name in ('shell', 'apply_patch')]
        hooks.verify_tools(allowed)
        for tool in ({'type': 'web_search'}, {'type': 'function', 'name': 'write_stdin'},
                     {'type': 'function', 'name': 'spawn_agent'}, {'type': 'function', 'name': 'mcp__x'}):
            with self.subTest(tool=tool), self.assertRaises(Refusal):
                hooks.verify_tools([*allowed, tool])
        with self.assertRaises(Refusal):
            hooks.verify_tools([])

    def test_after_write_is_informative_and_cannot_clear_a_pretool_denial(self):
        self.event.update(hook_event_name='PostToolUse', tool_name='apply_patch')
        self.event['tool_input']['command'] = '*** Begin Patch\n*** Add File: a\n+x\n*** End Patch'
        with mock.patch.object(hooks, 'run_guard', return_value='after_write') as run:
            self.assertEqual(self.decide(), 'after_write')
        self.assertEqual(run.call_args.args[0], 'after_write')


    @unittest.skipUnless(sys.platform == 'linux', 'Codex worker process groups require Linux')
    def test_reused_guard_rules_act_on_the_translated_role(self):
        for guard, command in (('guard_git', 'git push --force origin main'),
                               ('guard_infra', 'systemctl restart fixture'),
                               ('guard_coder', 'gh pr merge 1'),
                               ('guard_readonly', 'touch file')):
            with self.subTest(guard=guard):
                event = dict(self.event, agent_type='forge:review-judge', agent_id='fixture')
                if guard == 'guard_coder':
                    event['agent_type'] = 'forge:coder'
                event['tool_input'] = {'command': command}
                self.assertEqual(hooks.run_guard(guard, event, self.binding), guard)

    @unittest.skipUnless(sys.platform == 'linux', 'Codex worker process groups require Linux')
    def test_worker_can_clear_a_safe_read_for_every_guard(self):
        event = dict(self.event, agent_type='forge:review-judge', agent_id='fixture',
                     tool_input={'command': 'git status --short'})
        for guard in hooks.SHELL_GUARDS:
            with self.subTest(guard=guard):
                self.assertIsNone(hooks.run_guard(guard, event, self.binding))

    def test_patch_worker_batch_stops_before_the_host_timeout(self):
        self.event.update(tool_name='apply_patch')
        self.event['tool_input']['command'] = '*** Begin Patch\n*** Add File: a\n+x\n*** End Patch'
        with mock.patch.object(hooks.time, 'monotonic', side_effect=[100, 100, 109]), \
             mock.patch.object(hooks, 'run_guard') as run:
            self.binding['started'] = 1
            self.save()
            self.assertEqual(self.decide(), 'guard_timeout')
            run.assert_not_called()


@unittest.skipUnless(sys.platform == 'linux', 'Codex confinement is Linux-only')
class FrozenPreparation(unittest.TestCase):
    def test_preparation_pins_role_model_and_keys_outside_ticket_and_keeps_proof_gate(self):
        from dataclasses import replace

        from adapter_models import Resolved
        from trial.codex_confinement import VERSION, CodexAdapter
        from trial_support import TrialFixture

        fixture = TrialFixture()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        policy = replace(fixture.prepare(), version=VERSION)
        resolved = Resolved('codex', 'coder', 'courant', 'gpt-6.1-sol', 'high', VERSION, None, policy.base)
        for field in ('base', 'version', 'tool'):
            with self.subTest(field=field), self.assertRaises(Refusal):
                hooks.prepare_hooks(policy, replace(resolved, **{field: 'invalid'}), 'attempt', fixture.home / field)
        with self.assertRaises(Refusal):
            hooks.prepare_hooks(policy, resolved, 'attempt', fixture.worktree / 'authority')
        directory = fixture.home / 'authority'
        config = hooks.prepare_hooks(policy, resolved, 'attempt', directory)
        binding = hooks.read_binding(directory / 'binding.json')
        self.assertEqual(binding['role'], 'coder')
        self.assertEqual(binding['config'], {key: list(rows) for key, rows in policy.config.items()})
        self.assertTrue(config['features']['hooks'])
        self.assertFalse(config['features']['unified_exec'])
        self.assertEqual(config['model_reasoning_effort'], 'high')
        self.assertIn('PreToolUse', json.loads((directory / 'hooks.json').read_text())['hooks'])
        # Preparation remains separate from the authorization gate, even after files exist.
        from trial.launcher import Context
        context = Context('attempt', fixture.home / 'result.json', {}, policy)
        with self.assertRaisesRegex(Refusal, 'PREUVE_ABSENTE'):
            CodexAdapter().probe(context)
