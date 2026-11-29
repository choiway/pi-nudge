# Publishing to GitHub

## First publication

1. Choose the GitHub owner and create an empty `pi-nudge` repository. Replace
   `YOUR-USER` in README.md with that owner. Add `repository`, `homepage`, and
   `bugs` URLs to package.json using the actual repository URL.
2. Review the MIT license and optionally add the correct copyright attribution.
   Do not attribute work to someone without permission.
3. Run the checks in CONTRIBUTING.md and inspect `npm pack --dry-run`. Do not
   publish `.venv`, caches, credentials, or personal configuration.
4. This directory may not yet be a Git repository. If needed, initialize and
   review the initial commit before publishing:

   ```sh
   git init -b main
   git add .
   git diff --cached --stat
   git diff --cached
   git commit -m "Initial release of pi-nudge"
   git remote add origin https://github.com/YOUR-USER/pi-nudge.git
   git push -u origin main
   ```

5. Enable GitHub private vulnerability reporting and verify the CI workflow
   passes. Add repository topics such as `pi-package`, `neovim`, and `agent-skills`.

## Release checklist

- Update package.json's version and CHANGELOG.md; keep versions and tag examples
  consistent. Do not tag a version that already exists.
- Run all tests with Git, msgpack, and Neovim installed; verify none are skipped.
- Run `npm pack --dry-run` and review the file list.
- Manually verify a fresh clone installation using the README, `/skill:nudge`,
  file navigation, and Git hunk navigation in a two-pane session.
- Commit the release changes, push, and wait for CI to pass.
- Tag the tested commit and push the tag:

  ```sh
  git tag -a v0.1.0 -m "Nudge 0.1.0"
  git push origin v0.1.0
  ```

- Create a GitHub release for that tag using the changelog as release notes.
  GitHub supplies source archives; no compiled artifacts are needed.

Publishing to npm is optional and separate. Check package-name availability and
account access first; GitHub publication alone supports Pi's Git installer.
No workflow in this repository automatically publishes packages or releases.
