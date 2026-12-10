"""Select a pinned test checkout only after verifying the published installation."""
from pathlib import Path

from installed_release_guard import STAGE_A, check_installed


# Both commits contain byte-identical single-reader policy tests. The newer
# fixture models the absence of the optional lifetime pair at revision 30.
POLICY_SHA256 = "8ca60d7e2f3286d2fe3def97b3221eaa75d5df1537ea1c7c42bda8a2f7297c1d"
STAGE_A_TESTS = (STAGE_A["commit"], "f40f4654cc93956b4c991ddf3d580e195103f725ed7bf363f250a994738732a5")
LIFETIME_TESTS = ("2baea63d9a2440067b5462660d9b5f6cda0d5456",
                  "6a301daf8cac8f36754e9676427a02c732c506fd74bb1841cc11c3eaf3e47f09")


def _fixture_for(version):
    if version == STAGE_A["version"]:
        return STAGE_A_TESTS
    if tuple(map(int, version.split("."))) >= (0, 2, 35):
        return LIFETIME_TESTS
    raise ValueError("UNSUPPORTED_RETAINED_TEST_RUNTIME")


def verified_inputs(lock):
    identity = check_installed(lock)
    commit, digest = _fixture_for(identity["mcpVersion"])
    return identity, commit, digest


if __name__ == "__main__":
    print(verified_inputs(Path("ci/mcp-release.json"))[1])
