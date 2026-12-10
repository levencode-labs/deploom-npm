"""Guarded implementation of docs/RELEASING.md for the two accepted commits.

Run from a clean component checkout. No push or new tag without --push.
"""
from __future__ import annotations

import argparse
import re
import subprocess
import tomllib

from read_components import MCP, TARGETS


def git(*args):
    return subprocess.check_output(["git", *args], text=True).strip()


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=('core', 'mcp'))
    parser.add_argument('--push', action='store_true')
    args = parser.parse_args()
    version, sha, _ = TARGETS['wave1'][args.component]
    repo = 'levencode-labs/deploom-' + args.component
    tag = 'v' + version
    ref = 'refs/tags/' + tag
    for extra in ([], ['--push']):
        urls = git('remote', 'get-url', *extra, '--all', 'origin').splitlines()
        require(len(urls) == 1 and re.fullmatch(
            r'(?:https://github\.com/|git@github\.com:|ssh://git@github\.com/)' +
            re.escape(repo) + r'(?:\.git)?', urls[0], re.I), 'Unexpected origin; verify the intended clone')
    require(not git('status', '--porcelain'), 'Use a clean component checkout')
    subprocess.run(['git', 'fetch', '--no-recurse-submodules', 'origin', 'main:refs/remotes/origin/main', '--tags'], check=True)
    require(git('rev-parse', 'origin/main') == sha, 'Main changed: requalify before tagging')
    metadata = tomllib.loads(git('show', sha + ':pyproject.toml'))['project']
    require(metadata['name'] == 'deploom-' + args.component and metadata['version'] == version,
            'Unexpected source package or version')
    if args.component == 'mcp':
        link = git('ls-tree', sha, 'upstream/deploom').split()
        require(link == ['160000','commit',MCP['wave1'][0],'upstream/deploom'], 'Bundled Core pin differs')
    def remote():
        return {line.split()[1]:line.split()[0] for line in
                git('ls-remote', 'origin', 'refs/heads/main', ref, ref + '^{}').splitlines()}
    before = remote()
    require(before.get('refs/heads/main') == sha, 'Remote main changed: stop')
    if ref in before:
        require(before.get(ref+'^{}') == sha and git('cat-file', '-t', ref) == 'tag'
                and git('rev-parse', ref) == before[ref], 'Tag exists with wrong identity; never replace')
        print('ALREADY PRESENT; verify the release workflow', repo, tag, sha)
        return
    require(not git('tag', '--list', tag), 'Local tag exists: inspect it before any push')
    if not args.push:
        print('PREFLIGHT ONLY; no tag created', repo, tag, sha)
        return
    subprocess.run(['git', 'tag', '-a', tag, sha, '-m', 'Release ' + tag], check=True)
    require(git('cat-file', '-t', ref) == 'tag' and git('rev-parse', ref + '^{}') == sha,
            'Unexpected local tag identity')
    require(remote() == before, 'Remote changed after tag creation; inspect the local tag')
    subprocess.run(['git', '-c', 'push.followTags=false', 'push', 'origin', ref + ':' + ref], check=True)
    observed = remote()
    require(observed.get(ref) == git('rev-parse', ref) and observed.get(ref + '^{}') == sha,
            'Verify the remote tag manually before any retry')
    print('TAG VERIFIED; check Component release', repo, tag, sha)


if __name__ == '__main__':
    main()
