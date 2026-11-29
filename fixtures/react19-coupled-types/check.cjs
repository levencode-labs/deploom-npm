const assert = require("node:assert/strict");
const { spawnSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const fs = require("node:fs");
const { createRequire } = require("node:module");
const path = require("node:path");

const root = __dirname;
const packages = ["react", "react-dom", "@types/react", "@types/react-dom", "typescript"];
const options = ["--strict", "--target", "ES2022", "--module", "Node16", "--moduleResolution",
  "Node16", "--jsx", "react-jsx", "--types", "react,react-dom", "--noEmitOnError", "--pretty", "false"];
const html = "<strong>DepLoom coupled types</strong>";
const digest = (data, algorithm = "sha256", encoding = "hex") =>
  createHash(algorithm).update(data).digest(encoding);

function check(profile, source, expectedError) {
  const directory = path.join(root, profile);
  const requireProfile = createRequire(path.join(directory, "package.json"));
  const lockBytes = fs.readFileSync(path.join(directory, "package-lock.json"));
  const lock = JSON.parse(lockBytes);
  const versions = Object.fromEntries(packages.map((name) =>
    [name, requireProfile(name + "/package.json").version]));
  assert.deepEqual(versions, requireProfile("./package.json").dependencies);
  assert.equal(typeof requireProfile("react-dom/client").createRoot, "function");

  const temp = fs.mkdtempSync(path.join(directory, ".react-receipt-"));
  const file = path.join(temp, "app.tsx");
  const emitted = path.join(temp, "app.js");
  const sourceBytes = fs.readFileSync(path.join(root, source));
  try {
    fs.writeFileSync(file, sourceBytes, { flag: "wx" });
    const tsc = requireProfile.resolve("typescript/bin/tsc");
    const result = spawnSync(process.execPath, [tsc, ...options, file],
      { cwd: directory, encoding: "utf8", timeout: 60_000 });
    assert.ifError(result.error);
    const diagnostics = [...result.stdout.matchAll(/error TS(\d+):/g)].map(match => Number(match[1]));
    if (expectedError) {
      assert.equal(result.status, 1);
      assert.deepEqual(diagnostics, [expectedError], result.stdout);
      assert.equal(fs.existsSync(emitted), false);
    } else {
      assert.equal(result.status, 0, result.stdout + result.stderr);
      assert.deepEqual(diagnostics, []);
      const run = spawnSync(process.execPath, [emitted],
        { cwd: directory, encoding: "utf8", timeout: 30_000 });
      assert.ifError(run.error);
      assert.equal(run.status, 0, run.stderr);
      assert.equal(run.stdout.trim(), html);
      assert.equal(run.stderr, "");
    }
    return { profile, source, sourceSha256: digest(sourceBytes), versions,
      lockSha256: digest(lockBytes), diagnostics, html: expectedError ? null : html,
      archives: packages.map((name) => [name, lock.packages["node_modules/" + name]]) };
  } finally {
    if (fs.existsSync(emitted)) fs.unlinkSync(emitted);
    fs.unlinkSync(file);
    fs.rmdirSync(temp);
  }
}

async function verifyArchive(name, { version, resolved, integrity }) {
  assert.equal(new URL(resolved).origin, "https://registry.npmjs.org");
  const response = await fetch(resolved, { redirect: "error", signal: AbortSignal.timeout(60_000) });
  assert.equal(response.status, 200, name + "@" + version);
  const sha256 = createHash("sha256");
  const sha512 = createHash("sha512");
  let bytes = 0;
  for await (const chunk of response.body) {
    bytes += chunk.length;
    assert.ok(bytes <= 16 * 1024 * 1024, "archive size limit");
    sha256.update(chunk);
    sha512.update(chunk);
  }
  assert.ok(bytes > 0);
  assert.equal("sha512-" + sha512.digest("base64"), integrity, name + "@" + version);
  return { name, version, resolved, bytes, sha256: sha256.digest("hex"), integrity };
}

async function main() {
  const args = process.argv.slice(2);
  assert.ok(args.length === 0 || args.length === 1 && args[0] === "--archives");
  assert.equal(fs.readFileSync(path.join(root, "original.tsx"), "utf8").replace(
    "): JSX.Element", "): React.JSX.Element"), fs.readFileSync(path.join(root, "repaired.tsx"), "utf8"));
  const cases = [check("before", "original.tsx"), check("after", "original.tsx", 2503),
    check("after", "repaired.tsx")];
  const archives = [];
  if (args[0] === "--archives") {
    const unique = new Map(cases.flatMap(row => row.archives).map(
      ([name, record]) => [name + "@" + record.version, [name, record]]));
    for (const [name, record] of unique.values()) archives.push(await verifyArchive(name, record));
  }
  for (const row of cases) delete row.archives;
  console.log(JSON.stringify({ platform: process.platform, arch: process.arch,
    node: process.version, cases, archives }, null, 2));
}

main().catch(error => { console.error(error); process.exitCode = 1; });
