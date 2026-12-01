"""Guard the review boundary of the pinned Linux x64 nested sandbox policy."""
import hashlib
import json
from pathlib import Path
import unittest

POLICY = Path(__file__).with_name("sandbox_policy")


class SandboxPolicyTests(unittest.TestCase):
    def test_seccomp_preserves_moby_rules_and_limits_native_additions(self):
        policy = json.loads((POLICY / "seccomp.json").read_bytes())
        self.assertEqual(policy["defaultAction"], "SCMP_ACT_ERRNO")
        self.assertEqual(policy["defaultErrnoRet"], 1)
        self.assertEqual(policy["archMap"], [{"architecture": "SCMP_ARCH_X86_64", "subArchitectures": []}])
        baseline, native = policy["syscalls"][:-13], policy["syscalls"][-13:]
        canonical = json.dumps(baseline, sort_keys=True, separators=(",", ":")).encode()
        self.assertEqual(hashlib.sha256(canonical).hexdigest(),
                         "6678f808d75c0384bbd5dbfd94bf34233b0e9b33afb1cc7fc4757a933b99d172")
        self.assertTrue(all(entry["action"] == "SCMP_ACT_ALLOW" and len(entry["names"]) == 1 for entry in native))
        self.assertEqual({entry["names"][0] for entry in native},
                         {"clone", "unshare", "mount", "pivot_root", "umount2"})

        def is_allowed(name, index, value):
            for entry in native:
                if entry["names"] != [name]:
                    continue
                args = entry["args"]
                self.assertEqual(len(args), 1)
                condition, = args
                self.assertEqual(condition["index"], index)
                if condition["op"] == "SCMP_CMP_EQ" and value == condition["value"]:
                    return True
                if condition["op"] == "SCMP_CMP_MASKED_EQ" and value & condition["value"] == condition["valueTwo"]:
                    return True
            return False

        self.assertTrue(is_allowed("clone", 0, 0x78020011))
        self.assertFalse(is_allowed("clone", 0, 0x7C020011))  # NEWUTS
        self.assertFalse(is_allowed("clone", 0, 0x7A020011))  # NEWCGROUP
        self.assertTrue(is_allowed("unshare", 0, 0x10000000))
        self.assertFalse(is_allowed("unshare", 0, 0x10020000))  # includes NEWNS
        self.assertTrue(is_allowed("mount", 3, 0x9022 | 0x20000D))  # inherited mount flags
        self.assertFalse(is_allowed("mount", 3, 0x9020))  # remount absent NOSUID
        self.assertFalse(is_allowed("mount", 3, 0x2000))  # MS_MOVE
        self.assertFalse(is_allowed("mount", 3, 0xC0ED0006))  # magic applies only to initial rbind
        self.assertTrue(is_allowed("umount2", 1, 2))
        self.assertFalse(is_allowed("umount2", 1, 1))  # MNT_FORCE

    def test_apparmor_names_enforcing_profile_and_scopes_all_mounts(self):
        lines = (POLICY / "apparmor.profile").read_text(encoding="utf-8").splitlines()
        rules = [line.strip() for line in lines if line.strip() and not line.lstrip().startswith("#")]
        self.assertIn("profile deploom-codex-native-v1 flags=(attach_disconnected,mediate_deleted) {", rules)
        self.assertIn("deny @{PROC}/sysrq-trigger rwklx,", rules)
        self.assertIn("deny /sys/kernel/security/** rwklx,", rules)
        self.assertIn("mount options=rbind /bindfile?????? -> /newroot/codex/auth.json,", rules)
        for name in ("bin", "etc", "lib", "lib64", "usr"):
            self.assertIn(f"mount options=rbind /oldroot/{name}/ -> /newroot/{name}/,", rules)
        self.assertEqual([rule for rule in rules if rule.startswith("pivot_root")],
                         ["pivot_root oldroot=/tmp/oldroot/ /tmp/,", "pivot_root oldroot=/newroot/ /newroot/,"])
        self.assertEqual([rule for rule in rules if rule.startswith("umount")], ["umount /oldroot/,", "umount /,"])
        for rule in rules:
            if rule.startswith("mount "):
                self.assertIn(" -> /", rule)
                condition, target = rule.removesuffix(",").split(" -> ")
                source = condition.rsplit(" ", 1)[1]
                if source.startswith("/oldroot/"):
                    self.assertTrue(condition.startswith("mount options=rbind "))
                    self.assertEqual(source.removeprefix("/oldroot/"), target.removeprefix("/newroot/"))
                    self.assertNotIn("**", source)
                    self.assertNotIn(",.", source)
                if source.startswith("/newroot/proc/"):
                    self.assertEqual(source, target)
                    self.assertNotIn(",sysrq-trigger", source)
            self.assertNotIn(rule, {"mount,", "remount,", "umount,", "pivot_root,"})
        self.assertIn("mount fstype=tmpfs options=(nosuid,nodev) -> /newroot/{workspace,cache,tmp}/{.git,.agents,.codex,.aws}/,", rules)
