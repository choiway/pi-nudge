import importlib.machinery
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

HELPER = Path(__file__).resolve().parents[1] / 'skills/nudge/scripts/nudge'
loader = importlib.machinery.SourceFileLoader('nudge', str(HELPER))
spec = importlib.util.spec_from_loader(loader.name, loader)
nudge = importlib.util.module_from_spec(spec)
loader.exec_module(nudge)
try:
    import msgpack
except ImportError:
    msgpack = None


class Base(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='nudge-test-')
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.file = self.root / 'sample.txt'
        self.file.write_text('one\ntwo\nthree\n', encoding='utf-8')

    def cli(self, *args, code=0, env=None):
        proc = subprocess.run([sys.executable, str(HELPER), '--project', str(self.root),
                               *args], capture_output=True, text=True, env=env, timeout=15)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return proc


class Validation(Base):
    def test_help_and_arguments(self):
        self.assertIn('Type here', self.cli('--help').stdout)
        for args in [(), ('open',), ('open', '--line', '0', 'sample.txt'),
                     ('open', '--column', '-1', 'sample.txt'),
                     ('open', '--line', 'abc', 'sample.txt'),
                     ('open', '--line', '999999999999999999999', 'sample.txt'), ('bogus',)]:
            self.cli(*args, code=2)

    def test_resolution(self):
        self.assertEqual(nudge.resolve(self.root, 'sample.txt')[1], self.file)
        self.assertEqual(nudge.resolve(self.root, str(self.file))[1], self.file)
        for name in ["space quote'\" café.txt", '$(touch PWNED); echo x', '-dash.txt',
                     'a|b.txt', 'line\nbreak.txt']:
            p = self.root / name
            p.write_text('safe\n')
            self.assertEqual(nudge.resolve(self.root, name)[1], p)
        self.cli('open', 'absent', code=4)
        self.cli('open', '.', code=4)
        with self.assertRaises(nudge.Failure):
            nudge.resolve(self.root / 'absent', 'x')

    def test_missing_dependency(self):
        real_import = __import__
        def blocked(name, *args, **kwargs):
            if name == 'msgpack':
                raise ImportError('isolated dependency failure')
            return real_import(name, *args, **kwargs)
        with mock.patch('builtins.__import__', side_effect=blocked):
            with self.assertRaises(nudge.Failure) as error:
                nudge.RPC('/never-connect')
        self.assertEqual(error.exception.code, 3)
        self.assertIn('msgpack', error.exception.message)
        proc = subprocess.run([sys.executable, '-S', str(HELPER), '--project', str(self.root),
                               'open', 'sample.txt'], capture_output=True, text=True)
        self.assertEqual(proc.returncode, 3, proc.stderr)
        self.assertIn('Missing dependency', proc.stderr)

    @unittest.skipUnless(msgpack, 'msgpack not installed')
    def test_missing_socket_and_environment(self):
        missing = str(self.root / 'missing.sock')
        self.cli('--socket', missing, 'open', 'sample.txt', code=5)
        env = dict(os.environ, NVIM_REVIEW_SOCKET=missing)
        self.cli('open', 'sample.txt', code=5, env=env)
        # An ordinary file is not a listening socket either.
        self.cli('--socket', str(self.file), 'open', 'sample.txt', code=5)


@unittest.skipUnless(shutil.which('git'), 'git not available')
class GitTests(Base):
    def setUp(self):
        super().setUp()
        self.g('init', '-q')
        self.g('add', '--', 'sample.txt')
        self.g('-c', 'user.name=Nudge Test', '-c', 'user.email=nudge@example.invalid',
               'commit', '-qm', 'fixture')

    def g(self, *args):
        return subprocess.run(['git', '-C', str(self.root), *args], check=True,
                              capture_output=True)

    def listing(self, staged=False):
        args = ['hunks'] + (['--staged'] if staged else []) + ['sample.txt']
        return json.loads(self.cli(*args).stdout)

    def test_unstaged_and_staged(self):
        self.file.write_text('one\nTWO\nthree\n')
        self.assertEqual(self.listing()['hunks'][0]['line'], 2)
        self.assertEqual(self.listing(True)['hunks'], [])
        self.g('add', '--', 'sample.txt')
        self.assertEqual(self.listing()['hunks'], [])
        self.assertEqual(self.listing(True)['coordinates'], 'index')
        self.assertEqual(self.listing(True)['hunks'][0]['line'], 2)
        self.file.write_text('one\nTWO\nTHREE\n')
        self.cli('next', '--staged', 'sample.txt', code=7)

    def test_deletions_and_untracked(self):
        self.file.write_text('one\nthree\n')
        h = self.listing()['hunks'][0]
        self.assertEqual((h['line'], h['new_count']), (1, 0))
        self.file.write_text('two\nthree\n')
        self.assertEqual(self.listing()['hunks'][0]['line'], 1)
        self.file.unlink()
        self.assertEqual(self.listing()['hunks'][0]['new_count'], 0)
        self.cli('next', 'sample.txt', code=4)
        untracked = self.root / 'untracked.txt'
        untracked.write_text('new\n')
        self.cli('hunks', untracked.name, code=7)

    def test_no_hunks_and_missing_git(self):
        self.cli('next', 'sample.txt', code=6)
        with mock.patch.object(nudge.shutil, 'which', return_value=None):
            with self.assertRaises(nudge.Failure) as error:
                nudge.diff_hunks(self.root, self.file, False)
        self.assertEqual(error.exception.code, 3)

    def test_literal_git_path(self):
        p = self.root / ':(glob)* quote\'é.txt'
        p.write_text('old\n')
        self.g('add', '--', ':(literal)' + p.name)
        p.write_text('new\n')
        result = json.loads(self.cli('hunks', '--', p.name).stdout)
        self.assertEqual(result['hunks'][0]['line'], 1)


@unittest.skipUnless(shutil.which('nvim') and msgpack, 'requires nvim and msgpack')
class Integration(Base):
    def setUp(self):
        super().setUp()
        # Use a short, unique Unix socket path: never NVIM_REVIEW_SOCKET.
        self.socket = str(self.root / 'n.sock')
        self.log = tempfile.TemporaryFile()
        self.addCleanup(self.log.close)
        self.editor = subprocess.Popen(
            [shutil.which('nvim'), '--headless', '-u', 'NONE', '-i', 'NONE', '-n',
             '--listen', self.socket], cwd=self.root, stdout=self.log, stderr=self.log)
        self.addCleanup(self.stop_editor)
        deadline = time.monotonic() + 5
        while True:
            try:
                self.rpc = nudge.RPC(self.socket)
                self.addCleanup(self.rpc.close)
                break
            except nudge.Failure:
                if time.monotonic() >= deadline or self.editor.poll() is not None:
                    self.fail('Isolated Neovim failed to start')
                time.sleep(.03)

    def stop_editor(self):
        # Only terminate the child we created, never the user's editor.
        if self.editor.poll() is None:
            self.editor.terminate()
            try:
                self.editor.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.editor.kill()
                self.editor.wait(timeout=3)

    def lua(self, source, *args):
        return self.rpc.call('nvim_exec_lua', [source, list(args)])

    def nav(self, *args, code=0):
        return self.cli('--socket', self.socket, *args, code=code)

    def test_file_line_column_center_and_paths(self):
        self.lua('vim.o.lines=24; vim.o.columns=80')
        for name in ['sample.txt', "space quote'\" café.txt", '$(touch PWNED); echo x',
                     '-dash.txt', 'pipe|name.txt', 'line\nbreak.txt']:
            p = self.root / name
            p.write_text('abcdef\n' * 100)
            result = json.loads(self.nav('open', '--line', '50', '--column', '3',
                                         '--', name).stdout)
            self.assertEqual(result, {'path': str(p), 'line': 50, 'column': 3})
            self.assertEqual(self.lua('return vim.api.nvim_win_get_cursor(0)'), [50, 2])
            view = self.lua('return vim.fn.winsaveview()')
            height = self.lua('return vim.api.nvim_win_get_height(0)')
            self.assertLessEqual(abs((50 - view['topline']) - height // 2), 2)
        self.assertFalse((self.root / 'PWNED').exists())
        self.nav('open', str(self.file))
        self.assertEqual(self.lua('return vim.api.nvim_buf_get_name(0)'), str(self.file))

    def test_modified_buffer_preserved_even_with_wipe(self):
        old = self.lua("vim.o.hidden=false; local b=vim.api.nvim_get_current_buf(); "
                       "vim.bo[b].bufhidden='wipe'; "
                       "vim.api.nvim_buf_set_lines(b,0,-1,false,{'UNSAVED'}); return b")
        self.nav('open', '--line', '2', 'sample.txt')
        self.assertTrue(self.lua('return vim.api.nvim_buf_is_loaded(...)', old))
        self.assertEqual(self.lua('return vim.api.nvim_buf_get_lines(...,0,-1,false)', old), ['UNSAVED'])
        self.assertTrue(self.lua('return vim.bo[...].modified', old))
        self.assertEqual(self.lua('return vim.bo[...].bufhidden', old), 'wipe')
        self.assertFalse(self.lua('return vim.o.hidden'))
        self.assertEqual(self.file.read_text(), 'one\ntwo\nthree\n')

    def test_target_not_reloaded_and_hooks_suppressed(self):
        self.nav('open', 'sample.txt')
        self.lua("vim.api.nvim_buf_set_lines(0,0,1,false,{'UNSAVED'}); "
                 "vim.g.nudge_hook=0; vim.api.nvim_create_autocmd({'BufEnter','BufAdd','BufReadPost'}, "
                 "{callback=function() vim.g.nudge_hook=vim.g.nudge_hook+1 end})")
        other = self.root / 'other.txt'
        other.write_text('other\n')
        self.nav('open', other.name)
        self.nav('open', 'sample.txt')
        self.assertEqual(self.lua('return vim.api.nvim_buf_get_lines(0,0,1,false)'), ['UNSAVED'])
        self.assertEqual(self.lua('return vim.g.nudge_hook'), 0)
        self.assertEqual(self.lua('return vim.o.eventignore'), '')

    def test_invalid_location_unicode_and_restore(self):
        self.file.write_text('éx\n\n')
        self.nav('open', '--line', '3', 'sample.txt', code=6)
        self.nav('open', '--column', '99', 'sample.txt', code=6)
        self.nav('open', '--column', '2', 'sample.txt', code=6)
        self.nav('open', '--column', '3', 'sample.txt')
        self.assertEqual(self.lua('return vim.api.nvim_win_get_cursor(0)'), [1, 2])
        self.nav('open', '--line', '2', 'sample.txt')
        self.assertEqual(self.lua('return vim.o.eventignore'), '')

    def test_modelines_suppressed_and_special_window_refused(self):
        self.lua('vim.o.modeline=true; vim.o.modelines=5; vim.o.tabstop=8')
        p = self.root / 'modeline.txt'
        p.write_text('text\n# vim: set ts=13 :\n')
        self.nav('open', p.name)
        self.assertEqual(self.lua('return vim.bo.tabstop'), 8)
        self.assertTrue(self.lua('return vim.o.modeline'))
        self.lua("local b=vim.api.nvim_create_buf(false,true); "
                 "vim.api.nvim_open_win(b,true,{relative='editor',row=1,col=1,width=10,height=3})")
        self.nav('open', 'sample.txt', code=6)

    def test_non_normal_mode_refused(self):
        self.rpc.call('nvim_input', ['i'])
        # nvim_input is queued; the next RPC round trip observes its result.
        self.assertEqual(self.lua('return vim.api.nvim_get_mode().mode'), 'i')
        self.nav('open', 'sample.txt', code=6)
        self.assertEqual(self.lua('return vim.api.nvim_get_mode().mode'), 'i')

    @unittest.skipUnless(shutil.which('git'), 'requires git')
    def test_next_hunks_and_unsaved_target(self):
        def g(*args):
            subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True)
        g('init', '-q')
        self.file.write_text('one\ntwo\nthree\nfour\nfive\n')
        g('add', 'sample.txt')
        g('-c', 'user.name=Nudge Test', '-c', 'user.email=nudge@example.invalid',
          'commit', '-qm', 'fixture')
        self.file.write_text('one\nTWO\nthree\nfour\nFIVE\n')
        self.assertEqual(json.loads(self.nav('next', 'sample.txt').stdout)['line'], 2)
        self.assertEqual(json.loads(self.nav('next', 'sample.txt').stdout)['line'], 5)
        self.nav('next', 'sample.txt', code=6)
        self.lua("vim.api.nvim_win_set_cursor(0,{1,0}); "
                 "vim.api.nvim_buf_set_lines(0,0,1,false,{'UNSAVED'})")
        self.assertIn('Unsaved target', self.nav('next', 'sample.txt', code=6).stderr)

    @unittest.skipUnless(shutil.which('git'), 'requires git')
    def test_staged_deletion_hunks_and_untracked_open(self):
        def g(*args):
            subprocess.run(['git', '-C', str(self.root), *args], check=True, capture_output=True)
        g('init', '-q')
        g('add', 'sample.txt')
        g('-c', 'user.name=Nudge Test', '-c', 'user.email=nudge@example.invalid',
          'commit', '-qm', 'fixture')
        self.file.write_text('one\nthree\n')
        g('add', 'sample.txt')
        self.assertEqual(json.loads(self.nav('next', '--staged', 'sample.txt').stdout)['line'], 1)
        self.nav('next', '--staged', 'sample.txt', code=6)
        untracked = self.root / 'new.txt'
        untracked.write_text('new\n')
        self.nav('open', untracked.name)
        self.assertEqual(json.loads(self.nav('next', '--staged', 'sample.txt').stdout)['line'], 1)
        self.file.unlink()
        self.nav('next', 'sample.txt', code=4)


if __name__ == '__main__':
    unittest.main()
