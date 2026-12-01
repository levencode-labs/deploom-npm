#!/usr/bin/env bash
# Use only on the fresh GitHub-hosted production qualification runner.
set -euo pipefail

policy_dir=qualification/codex-trials/sandbox_policy
profile="$policy_dir/apparmor.profile"
name=deploom-codex-native-v1
profiles=/sys/kernel/security/apparmor/profiles
receipt=build/codex-native-policy.txt
mkdir -p build
set -o noclobber
{
  sha256sum "$policy_dir/seccomp.json" "$profile"
  uname -rm
  docker version --format '{{.Server.Version}} {{.Server.GitCommit}}'
  docker info --format '{{json .SecurityOptions}} {{.DefaultRuntime}}'
  apparmor_parser --version
} > "$receipt"
set +o noclobber

test "$(uname -m)" = x86_64
test "$(docker version --format '{{.Server.Version}} {{.Server.GitCommit}}')" = '28.0.4 6430e49'
test "$(docker info --format '{{.DefaultRuntime}}')" = runc
security_options="$(docker info --format '{{json .SecurityOptions}}')"
[[ "$security_options" == *'"name=seccomp,profile=builtin"'* ]]
[[ "$security_options" == *'"name=apparmor"'* ]]
dockerd_pid="$(systemctl show docker.service --property MainPID --value)"
[[ "$dockerd_pid" =~ ^[1-9][0-9]*$ ]]
sudo -n grep -Fx unconfined "/proc/$dockerd_pid/attr/current" >> "$receipt"
loaded_profiles="$(sudo -n cat "$profiles")"
if grep -Fq "$name (" <<< "$loaded_profiles"; then
  printf '%s\n' 'profileState=UNEXPECTED_PREEXISTING' >> "$receipt"
  exit 1
fi

compiled="$(mktemp "$RUNNER_TEMP/deploom-codex-native.XXXXXX")"
owned_profile=0
cleanup() {
  local result=$?
  local containers remaining
  trap - EXIT
  if [[ "$owned_profile" == 1 ]]; then
    # Retain enforcement if Docker cannot prove that the probe containers exited.
    if containers="$(docker ps -aq --filter label=org.deploom.trial)" && [[ -z "$containers" ]] &&
       sudo -n apparmor_parser --skip-cache --remove "$profile" &&
       remaining="$(sudo -n cat "$profiles")" && ! grep -Fq "$name (" <<< "$remaining"; then
      printf '%s\n' 'profileCleanup=PASS' >> "$receipt"
    else
      printf '%s\n' 'profileCleanup=UNPROVEN' >> "$receipt"
      result=1
    fi
  fi
  rm -f -- "$compiled"
  exit "$result"
}
trap cleanup EXIT
trap 'exit 130' INT
trap 'exit 143' TERM

apparmor_parser --skip-cache --skip-kernel-load --Werror=rule-not-enforced --stdout "$profile" > "$compiled"
test -s "$compiled"
printf 'compiledProfileSha256=%s\n' "$(sha256sum "$compiled" | cut -d ' ' -f 1)" >> "$receipt"
sudo -n apparmor_parser --skip-cache --binary --add "$compiled"
owned_profile=1
sudo -n grep -Fx "$name (enforce)" "$profiles" >> "$receipt"

"$@"
