"""Guarded implementation of docs/RELEASING.md for the two accepted commits.

Run from a clean component checkout. No push or new tag without --push.
"""
from __future__ import annotations

import argparse
import os
import re
import subprocess
import tomllib

from read_components import MCP, TARGETS


def git(*args):
    return subprocess.check_output(["git", *args]).decode("utf-8", "surrogateescape").strip()


def require(ok, reason):
    if not ok:
        raise SystemExit(reason)


def fetch(refspec):
    # A short 'main:...' with prune enabled can delete origin/main during fetch.
    subprocess.run(['git', 'fetch', '--no-prune', '--no-prune-tags', '--no-tags',
                    '--no-recurse-submodules', '--refmap=', 'origin', refspec], check=True)


def verify_tag(oid, tag, sha, *, resume=False):
    require(git('cat-file', '-t', oid) == 'tag', 'Expected an annotated tag')
    raw = subprocess.check_output(['git', 'cat-file', 'tag', oid])
    header, _, body = raw.partition(b'\n\n')
    require(header.splitlines()[:3] == [b'object ' + sha.encode(), b'type commit',
                                        b'tag ' + tag.encode()], 'Tag identity mismatch, stop')
    if resume:
        require(body == ('Release ' + tag + '\n').encode(),
                'Local tag has a different annotation. Inspect it before publishing.')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('component', choices=('core', 'mcp'))
    parser.add_argument('--repo', help='Path to an existing component checkout')
    parser.add_argument('--push', action='store_true')
    args = parser.parse_args()
    if args.repo:
        os.chdir(args.repo)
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
    fetch('refs/heads/main:refs/remotes/origin/main')
    require(git('rev-parse', 'refs/remotes/origin/main') == sha, 'Main changed: requalify before tagging')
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
    local = git('rev-parse', ref) if git('tag', '--list', tag) else None
    if ref in before:
        require(before.get(ref+'^{}') == sha and local in (None, before[ref]),
                'Tag exists with wrong identity, never replace it')
        if local is None:
            fetch(ref)  # Read the tag object without modifying local tags.
        verify_tag(before[ref], tag, sha)
        require(remote() == before, 'Remote changed while checking the existing tag')
        print('ALREADY PRESENT; verify the release workflow', repo, tag, sha)
        return
    if local:
        verify_tag(local, tag, sha, resume=True)
        print('VERIFIED LOCAL TAG; resuming interrupted publication', repo, tag, local)
    if not args.push:
        print('PREFLIGHT ONLY; no tag created', repo, tag, sha)
        return
    if local is None:
        subprocess.run(['git', 'tag', '-a', tag, sha, '-m', 'Release ' + tag], check=True)
        local = git('rev-parse', ref)
        verify_tag(local, tag, sha)
    require(remote() == before, 'Remote changed after tag creation; inspect the local tag')
    subprocess.run(['git', '-c', 'push.followTags=false', 'push', 'origin', local + ':' + ref], check=True)
    observed = remote()
    require(observed.get(ref) == local and observed.get(ref + '^{}') == sha,
            'Verify the remote tag manually before any retry')
    print('TAG VERIFIED; check Component release', repo, tag, sha)


if __name__ == '__main__':
    main()
