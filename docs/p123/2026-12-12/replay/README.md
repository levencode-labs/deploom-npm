# Installed upgrade and rollback of the published archives

[Run 48929301785](https://github.com/levencode-labs/deploom-npm/actions/runs/48929301785)
tested the four platforms at verifier commit
`36c9dc4f90de21d2d28b5d7ccc1235bede392433`. This is the verifier revision.
The tested package commits are `a000d33d72aa47fd734cc627a30bbf5c76d7a37d`
(0.2.31) and `bac5bc7f36c09254ed45bb4a39aa0ab621c0adb8` (0.2.32).
[The artifact list](artifacts.json) gives sizes, verified ZIP hashes and
expiration times. Each pair of files in this directory is copied from its
corresponding ZIP. The single nested receipt is stored alongside inputs.json.

Run `python3 -B verify.py` to compare every receipt to both public readbacks
and the exact production wheel. Linux x64 and ARM64 used loopback-only
network namespaces. macOS ARM64 used its network sandbox. Windows x64
observed proxy traffic. No proxy requests were seen. The Codex launcher
survived interrupted setup, updated, then rolled back. Every run verified
315 installed files and the private signed fixture, wrong-digest and
no-opt-in controls. Client registration across all three clients is covered
separately by the original [release jobs](../registry-clients.json).
