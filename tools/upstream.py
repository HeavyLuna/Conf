"""Shared Git checkout helpers for platform generators."""
import subprocess


def git(*args, cwd=None):
    return subprocess.check_output(['git', *args], cwd=cwd, text=True).strip()


def checkout(cache, remote, branch, refresh):
    if not cache.exists():
        subprocess.run(['git', 'clone', '--branch=' + branch, remote, str(cache)], cwd=None, check=True)
    elif (git('rev-parse', '--show-toplevel', cwd=cache) != str(cache)
          or git('remote', 'get-url', 'origin', cwd=cache) != remote):
        raise ValueError(f'Unexpected upstream checkout: {cache}')
    else:
        if git('status', '--porcelain', cwd=cache):
            raise ValueError(f'Upstream checkout has local changes: {cache}')
        if refresh:
            if git('branch', '--show-current', cwd=cache) != branch:
                raise ValueError(f'Expected {branch} branch: {cache}')
            git('pull', '--ff-only', 'origin', branch, cwd=cache)
    return git('rev-parse', 'HEAD', cwd=cache)


