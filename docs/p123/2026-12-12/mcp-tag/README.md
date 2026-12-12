# MCP 0.2.36 tag helper

Use only after npm 0.2.32 publication and installed readback. This helper
runs the protected-main tag procedure from the MCP release guide.
It does not release npm, change a checkout, replace a tag or change Git config.
It checks the remote, the accepted main commit and tree, the Core gitlink,
release manifest, schemas and Skill files before creating an annotation.

Build the ZIP with Python 3.12 from this directory in a clean temporary copy.
For the offline Linux test harness put an ordinary shallow clone named
`mcp` at the accepted commit next to the copied directory. Only local Git
objects from that clone are used. Run these commands in the copy.

```sh
python3 -I -B build.py
python3 -I -B test_tags.py
```

The first fixture failed because its local test transport did not accept
Git's protocol option. The diagnostic log has local paths redacted. The
corrected harness passed all 26 cases on Linux. The helper was also run
in check-only mode on the accepted GitHub main. Windows execution remains
unverified. The original ZIP SHA-256 was
`b9a4b06446ee045ddfc7c55bc389b6374c91b6fae4a1a61f99052ca299cfef08`.

Run the following commands from the parent of the clean MCP clone.
The second command publishes only the annotated tag and starts the existing
component release checks. The first command only verifies the inputs.

```powershell
python -I -B .\DepLoom-Tag-mcp-0.2.36.zip --repo .\deploom-mcp
python -I -B .\DepLoom-Tag-mcp-0.2.36.zip --repo .\deploom-mcp --push
```
