#!/usr/bin/env python3
"""Isolated DSH packaging, registration, and rollback checks."""

import contextlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('guard_installer', ROOT / 'install.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class DshInstallTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='guard-dsh-install-')
        self.addCleanup(temporary.cleanup)
        self.home = Path(temporary.name) / "home with space's $value"
        self.dsh_home = self.home / '.dsh'
        self.target = self.dsh_home / 'plugins/doc-phase-guard'

    def run_cli(self, *args, env=None):
        return subprocess.run(
            ['python3', str(ROOT / 'install.py'), '--target', 'dsh', '--home', str(self.home), *args],
            capture_output=True, text=True, check=True, env=env,
        )

    def test_custom_home_packages_without_touching_other_hosts(self):
        outside = self.home.parent / 'outside-dsh'
        result = self.run_cli(env={**os.environ, 'DSH_HOME': str(outside)})
        self.assertIn('registration skipped', result.stdout)
        self.assertFalse(outside.exists())
        self.assertFalse((self.home / '.claude').exists())
        self.assertFalse((self.home / '.agents').exists())
        self.assertEqual(
            (self.target / 'lib/doc_phase_guard_hook.py').read_bytes(),
            (ROOT / 'src/doc_phase_guard_hook.py').read_bytes(),
        )
        data = json.loads((self.target / 'package.json').read_text())
        self.assertEqual(data['name'], 'dsh-doc-phase-guard')
        self.assertTrue((self.target / data['dsh']['bundle']['patch']).is_file())
        for name in ('doc-phase-guard', 'doc-phase-guard-init'):
            self.assertEqual(
                (self.target / 'skills' / name / 'SKILL.md').read_bytes(),
                (ROOT / 'codex-plugin/skills' / name / 'SKILL.md').read_bytes(),
            )

    def test_custom_dsh_home_and_repeat_install_preserve_profile(self):
        custom = self.home / 'custom-dsh'
        profile = custom / 'profiles/headless/cordis.patch.yml'
        profile.parent.mkdir(parents=True)
        profile.write_text('existing profile config\n')
        for _ in range(2):
            result = self.run_cli('--dsh-home', str(custom), '--dsh-profile', 'headless', '--skip-dsh-add')
            self.assertIn('--profile headless', result.stdout)
        self.assertEqual(profile.read_text(), 'existing profile config\n')
        self.assertFalse(self.dsh_home.exists())
        self.assertEqual(len(list((custom / 'plugins').iterdir())), 1)

    def test_registration_uses_argument_array_and_selected_home(self):
        with patch.object(Path, 'home', return_value=self.home), patch.object(installer.shutil, 'which', return_value='/bin/dsh'), patch.object(installer.subprocess, 'run') as run, contextlib.redirect_stdout(io.StringIO()):
            installer.install_dsh(self.home, self.dsh_home, 'headless', False)
        args, kwargs = run.call_args
        self.assertEqual(args[0], ['dsh', 'plugin', '--profile', 'headless', 'add', f'file:{self.target}'])
        self.assertEqual(kwargs['env']['DSH_HOME'], str(self.dsh_home))
        self.assertTrue(kwargs['check'])

    def test_failed_registration_restores_previous_bundle(self):
        self.run_cli('--skip-dsh-add')
        marker = self.target / 'previous-version'
        marker.write_text('keep')
        with patch.object(Path, 'home', return_value=self.home), patch.object(installer.shutil, 'which', return_value='/bin/dsh'), patch.object(installer.subprocess, 'run', side_effect=subprocess.CalledProcessError(1, 'dsh')):
            with self.assertRaises(subprocess.CalledProcessError):
                installer.install_dsh(self.home, self.dsh_home, 'web', False)
        self.assertEqual(marker.read_text(), 'keep')

    def test_invalid_profile_is_rejected_before_writes(self):
        for profile in ('../other', '--option', '', 'a/b'):
            with self.subTest(profile=profile), self.assertRaises(ValueError):
                installer.install_dsh(self.home, self.dsh_home, profile, True)
        self.assertFalse(self.dsh_home.exists())


if __name__ == '__main__':
    unittest.main()
