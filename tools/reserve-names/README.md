# Registry preparation

Each name has a local 0.0.1 starter for npm, PyPI and crates.io. These are review artifacts. An empty name-holding release can be removed under registry policy. Review [PyPI name retention](https://peps.python.org/pep-0541/#invalid-projects), [npm disputes](https://docs.npmjs.com/policies/disputes) and [crates.io package policies](https://crates.io/policies) before uploading. Publish a functional release for each project when ready. Publishing the primary placeholder consumes the scaffold's own 0.0.1 version.

From the repository root, choose one reviewed name per run. PowerShell commands below build or inspect locally first.

```powershell
$name = 'fundingkit' # or marginkit, feekit, carrykit, legkit, pnlkit
$project = (Resolve-Path "tools/reserve-names/$name").Path
Push-Location "$project/npm"
npm.cmd pack --dry-run
Pop-Location
uv build "$project/python" --out-dir "$project/python/dist"
cargo package --allow-dirty --manifest-path "$project/rust/Cargo.toml"
```

When the project is ready for a real public release, use the registry account that should own it. These separate commands perform the uploads.

```powershell
Push-Location "$project/npm"
npm.cmd publish --access public
Pop-Location
uv publish "$project/python/dist/*"
cargo publish --manifest-path "$project/rust/Cargo.toml"
```

Create the fundingkit organization in GitHub, then an empty fundingkit repository under that organization. After local review and push approval:

```powershell
git remote add origin https://github.com/fundingkit/fundingkit.git
git push -u origin main
```
