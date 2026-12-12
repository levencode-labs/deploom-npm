"""Offline test harness. SSH transport is a local executable restricted to one bare test repo."""
import hashlib
import os
import pathlib
import platform
import shutil
import shlex
import subprocess
import sys
import tempfile
import unittest
import zipfile

P=pathlib.Path
ROOT=P.cwd()
ZIP=ROOT/'DepLoom-Tag-mcp-0.2.36.zip'
SHA='435cd5be866336cc832aaa37163ba20cf8e58fff'
REF='refs/tags/v0.2.36'
TAG='v0.2.36'
URL='git@github.com:levencode-labs/deploom-mcp.git'
MAIN='refs/heads/main'
OLD='refs/tags/not-for-push'
MSG='Release '+TAG


def cmd(*a, cwd=ROOT, data=None, check=True):
    result=subprocess.run(a,cwd=cwd,env=ENV,stdout=subprocess.PIPE,stderr=subprocess.PIPE,input=data,timeout=30)
    if check and result.returncode:
        raise RuntimeError((a, result.returncode, result.stdout, result.stderr))
    return result


def git(cwd,*args, data=None): return cmd('git',*args,cwd=cwd,data=data).stdout.strip().decode('ascii')


def setup(tmp):
    global ENV,SEED,CHECKOUT,REMOTE,SSH
    SEED=tmp/'seed.git'
    REMOTE=tmp/'bare.git'
    CHECKOUT=tmp/'local clone'
    SSH=tmp/'ssh-local.sh'
    SSH.write_text("""#!/bin/sh
set -eu
if [ "$#" = 4 ] && [ "$1" = "-o" ] && [ "$2" = "SendEnv=GIT_PROTOCOL" ]; then shift 2; fi
[ "$#" = 2 ] && [ "$1" = 'git@github.com' ] || exit 12
case "$2" in
  "git-upload-pack 'levencode-labs/deploom-mcp.git'") exec git-upload-pack "$LOCAL_REMOTE" ;;
  "git-receive-pack 'levencode-labs/deploom-mcp.git'")
    if [ -f "$LOCAL_REMOTE/reject" ]; then exit 11; fi
    exec git-receive-pack "$LOCAL_REMOTE" ;;
  *) exit 13 ;;
esac
""")
    SSH.chmod(0o700)
    ENV={k:v for k,v in os.environ.items() if not k.startswith('GIT_')}
    ENV.update({'GIT_SSH_COMMAND':shlex.quote(str(SSH)),'GIT_SSH_VARIANT':'ssh',
            'GIT_ALLOW_PROTOCOL':'ssh:file','GIT_TERMINAL_PROMPT':'0','GIT_CONFIG_NOSYSTEM':'1',
            'GIT_CONFIG_GLOBAL':os.devnull,'GIT_AUTHOR_NAME':'Test','GIT_COMMITTER_NAME':'Test',
            'GIT_AUTHOR_EMAIL':'test@example.invalid','GIT_COMMITTER_EMAIL':'test@example.invalid',
            'LOCAL_REMOTE':str(REMOTE),'HOME':str(tmp),'TMPDIR':str(tmp),'XDG_CONFIG_HOME':str(tmp)})
    git(tmp,'init','--bare','--initial-branch=main',str(SEED))
    # Copy only read-only source objects, without network, hooks, refs, config or credentials.
    shutil.copytree(ROOT.parent/'mcp/.git/objects',SEED/'objects',dirs_exist_ok=True)
    assert not (SEED/'objects/info/alternates').exists()
    (SEED/'shallow').write_text(SHA+'\n')
    git(SEED,'update-ref',MAIN,SHA)
    git(tmp,'clone','--no-local','--depth=1',str(SEED),str(tmp/'base'))
    git(tmp/'base','remote','set-url','origin',URL)


class Test(unittest.TestCase):
    def setUp(self):
        for r in [REMOTE,CHECKOUT]:
            if r.exists(): shutil.rmtree(r)
        shutil.copytree(SEED,REMOTE)
        shutil.copytree(CHECKOUT.parent/'base', CHECKOUT)

    def run_zip(self, msg, push=True, success=True, args=(), exe=ZIP, other_env=None):
        # Assert local transport, even when running an isolated negative case.
        self.assertEqual(ENV['GIT_SSH_COMMAND'],shlex.quote(str(SSH)))
        self.assertTrue(SSH.is_file())
        self.assertEqual(ENV['LOCAL_REMOTE'],str(REMOTE))
        cfg=(CHECKOUT/'.git/config').read_bytes()
        before=self.refs(REMOTE)
        rc=cmd(sys.executable,'-I','-B',str(exe),'--repo',str(CHECKOUT),
               *(['--push'] if push else []),*args,check=False)
        output=(rc.stdout+rc.stderr).decode(errors='replace')
        self.assertEqual(rc.returncode==0,success,output)
        self.assertIn(msg,output)
        self.assertEqual((CHECKOUT/'.git/config').read_bytes(),cfg)
        after=self.refs(REMOTE)
        if success and push and 'TAG VERIFIED' in output:
            self.assertEqual(before,{k:v for k,v in after.items() if k!=REF})
            self.assertEqual(git(REMOTE,'cat-file','-t',REF),'tag')
            self.assertEqual(git(REMOTE,'rev-parse',REF+'^{}'),SHA)
            self.assertEqual(git(CHECKOUT,'rev-parse',REF), after[REF])
        else:
            self.assertEqual(before,after)
        return output

    @staticmethod
    def refs(repo):
        return {s.split()[1]:s.split()[0] for s in git(repo,'show-ref').splitlines()}

    def tag(self,repo=None, message=MSG, sha=SHA, tag=TAG):
        git(repo or CHECKOUT,'tag','-a',tag,sha,'-m',message)

    def other_commit(self,repo):
        return git(repo,'commit-tree',SHA+'^{tree}','-p',SHA,'-m','unqualified')

    def test_01_preflight(self):
        before=self.refs(CHECKOUT)
        self.run_zip('PREFLIGHT ONLY',push=False)
        self.assertEqual(before,self.refs(CHECKOUT))

    def test_02_publish_and_repeat(self):
        self.run_zip('TAG VERIFIED')
        self.run_zip('ALREADY PRESENT')
        self.assertEqual(git(REMOTE,'cat-file','tag',REF).split('\n\n')[1],MSG)

    def test_03_remote_existing_no_local_and_prune(self):
        self.tag(REMOTE)
        self.tag(tag='not-for-push')
        for key in ['fetch.prune','fetch.pruneTags','remote.origin.prune','remote.origin.pruneTags']:
            git(CHECKOUT,'config',key,'true')
        before=self.refs(CHECKOUT)
        self.run_zip('ALREADY PRESENT')
        self.assertEqual(before,self.refs(CHECKOUT))

    def test_04_untracked(self):
        (CHECKOUT/'dirty').write_text('dirty')
        self.run_zip('clean checkout',success=False)

    def test_05_tracked(self):
        (CHECKOUT/'pyproject.toml').write_text('modified')
        git(CHECKOUT,'add','pyproject.toml')
        self.run_zip('clean checkout',success=False)

    def test_06_wrong_origin(self):
        git(CHECKOUT,'remote','set-url','origin',URL+'.invalid')
        self.run_zip('Unexpected origin',success=False)

    def test_07_wrong_push_origin(self):
        git(CHECKOUT,'remote','set-url','--push','origin',URL.replace('-mcp','-core'))
        self.run_zip('Unexpected origin',success=False)

    def test_08_multiple_push_urls(self):
        for _ in range(2): git(CHECKOUT,'remote','set-url','--add','--push','origin',URL)
        self.run_zip('Unexpected origin',success=False)

    def test_09_remote_main_changed(self):
        git(REMOTE,'update-ref',MAIN,self.other_commit(REMOTE))
        self.run_zip('Remote main changed',success=False)

    def test_10_lightweight_remote(self):
        git(REMOTE,'tag',TAG,SHA)
        self.run_zip('Existing remote tag',success=False)

    def test_11_wrong_remote_target(self):
        self.tag(REMOTE,sha=self.other_commit(REMOTE))
        self.run_zip('Existing remote tag',success=False)

    def test_12_local_lightweight(self):
        git(CHECKOUT,'tag',TAG,SHA)
        self.run_zip('Expected an annotated tag',success=False)

    def test_13_wrong_local_target(self):
        self.tag(sha=self.other_commit(CHECKOUT))
        self.run_zip('Tag identity mismatch',success=False)

    def test_14_local_wrong_annotation(self):
        self.tag(message='another purpose')
        self.run_zip('Unexpected local annotation',success=False)

    def test_15_conflicting_tags(self):
        self.tag()
        self.tag(REMOTE,message='different object')
        self.run_zip('local and remote tags differ',success=False)

    def test_16_relabelled_tag(self):
        self.tag(REMOTE,tag='a-different-tag')
        git(REMOTE,'update-ref',REF,git(REMOTE,'rev-parse','refs/tags/a-different-tag'))
        self.run_zip('Tag identity mismatch',success=False)

    def test_17_resume_after_failed_push(self):
        (REMOTE/'reject').touch()
        self.run_zip('Git operation failed',success=False)
        oid=git(CHECKOUT,'rev-parse',REF)
        (REMOTE/'reject').unlink()
        self.assertIn('VERIFIED LOCAL TAG',self.run_zip('TAG VERIFIED'))
        self.assertEqual(oid,git(REMOTE,'rev-parse',REF))

    def test_18_follow_tags_mirror_and_extra_pushes(self):
        self.tag(tag='not-for-push')
        git(CHECKOUT,'branch','never-publish')
        self.tag(REMOTE,tag='keep-remote-tag')
        for k,v in [('push.followTags','true'),('remote.origin.mirror','true'),
                    ('push.pushOption','unexpected_option'),('remote.origin.push','refs/heads/*:refs/heads/*'),
                    ('push.recurseSubmodules','on-demand')]:
            git(CHECKOUT,'config',k,v)
        self.run_zip('TAG VERIFIED')
        self.assertEqual(set(self.refs(REMOTE)),{MAIN,'refs/tags/keep-remote-tag',REF})

    def test_19_stale_clean_checkout(self):
        shutil.rmtree(CHECKOUT)
        git(ROOT,'init','--initial-branch=main',str(CHECKOUT))
        git(CHECKOUT,'commit','--allow-empty','-m','local-base')
        git(CHECKOUT,'remote','add','origin',URL)
        git(CHECKOUT,'update-ref','refs/remotes/origin/main',git(CHECKOUT,'rev-parse','HEAD'))
        git(CHECKOUT,'config','fetch.prune','true')
        git(CHECKOUT,'config','fetch.pruneTags','true')
        self.tag(tag='not-for-push',sha='HEAD')
        before=self.refs(CHECKOUT)
        self.run_zip('TAG VERIFIED')
        self.assertEqual(before,{k:v for k,v in self.refs(CHECKOUT).items() if k!=REF})
        self.assertFalse((CHECKOUT/'.git/FETCH_HEAD').exists())

    def test_20_abbreviated_push_rejected(self):
        self.run_zip('unrecognized arguments',push=False,success=False,args=('--pu',))

    def test_21_no_version_override(self):
        self.run_zip('unrecognized arguments',success=False,args=('--tag','v0.2.37'))

    def bad_constant(self, name, reason):
        original=zipfile.ZipFile(ZIP).read('__main__.py')
        marker=(name+' = "').encode()
        self.assertEqual(original.count(marker),1)
        mutant=CHECKOUT.parent/'negative.zip'
        with zipfile.ZipFile(mutant,'w') as z: z.writestr('__main__.py',original.replace(marker,marker+b'0'))
        self.run_zip(reason,success=False,exe=mutant)
        self.assertNotIn(REF,self.refs(CHECKOUT))

    def test_22_manifest_binding(self):
        self.bad_constant('MANIFEST','Unexpected release-manifest.json')

    def test_23_pin_binding(self):
        self.bad_constant('CORE','Bundled Core pin mismatch')

    def test_24_tree_binding(self):
        self.bad_constant('TREE','Unexpected release tree')

    def test_25_pre_push_hook_preserved(self):
        hook=CHECKOUT/'.git/hooks/pre-push'
        hook.write_text('#!/bin/sh\necho pre-push-reject >&2\nexit 1\n')
        hook.chmod(0o700)
        self.run_zip('pre-push-reject',success=False)

    def test_26_nested_tag_rejected(self):
        self.tag(REMOTE,tag='other')
        self.tag(REMOTE,sha='other')
        self.run_zip('Tag identity mismatch',success=False)


if __name__=='__main__':
    with tempfile.TemporaryDirectory(prefix='fixtures-',dir=ROOT) as name:
        setup(P(name))
        print(platform.system(),platform.machine(),sys.version.split()[0],git(ROOT,'--version'),flush=True)
        print(ZIP.name,hashlib.sha256(ZIP.read_bytes()).hexdigest(),flush=True)
        unittest.main(verbosity=2)
