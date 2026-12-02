# Releasing a new version

Argus uses [semantic versioning](https://semver.org/): `MAJOR.MINOR.PATCH`.

- **PATCH** (0.2.0 → 0.2.1): bug fixes only.
- **MINOR** (0.2.1 → 0.3.0): new features that keep scan history, settings and command-line options working.
- **MAJOR** (0.x → 1.0.0): changes that break something users rely on.

## Where the version lives

The version is written in exactly one place: `__version__` in `src/codereview/__init__.py`.

- `pyproject.toml` reads it (`dynamic = ["version"]`).
- The About page, the sidebar, the update check and the package file names all use it.
- The in-app release notes (`src/codereview/release_notes.py`) add a build number for each change. Its last entry must have the same version (a test checks this).

## Steps

1. **Bump the version.** Change `__version__` in `src/codereview/__init__.py`. Add an entry for the new build at the end of `BUILDS` in `src/codereview/release_notes.py`.
2. **Update the CHANGELOG.** Move the items under `## [Unreleased]` into a new section `## [x.y.z] - YYYY-MM-DD`. Leave an empty `Unreleased` section at the top.
3. **Write the release notes.** Create `docs/releases/vx.y.z.md`; the release workflow uses it as the release text. Start from the previous one: the download block at the top, first-launch steps, highlights. Then run `python tools/download_table.py`: it rewrites the download tables (every file name a direct download link for the new version) in the README files and the release notes. A test fails if you forget.
4. **Run the tests**, then commit and push to `main`. Wait for CI to pass on Windows and Linux.
5. **Tag the commit.**
   ```sh
   git tag -a vx.y.z -m "Argus x.y.z"
   git push origin vx.y.z
   ```
6. **Let GitHub Actions build the packages.** The `Release` workflow:
   - checks that the tag matches `__version__`;
   - builds every platform (Windows x64 and ARM64, Linux x64 and ARM64, macOS Apple silicon and Intel);
   - smoke-tests each package (scan a sample, open every page);
   - uploads everything to a **draft** release.
7. **Check the draft** on the Releases page:
   - every expected file is there (six platforms);
   - the notes are right;
   - the Windows installer runs on a test machine.
8. **Publish.** Press **Publish release**. Do not mark it as a pre-release unless it is one: running copies of Argus check `releases/latest`, which skips pre-releases.

## How users learn about it

- **In the app.** About once a day after starting, Argus reads the latest published release from the GitHub API. Nothing is sent, and offline mode and the setting in Settings → About and maintenance turn it off. If the release is newer than the running version, a note appears at the bottom right. Its **Download** button opens the file for that computer's system and processor, for example `Argus-x.y.z-macos-arm64.dmg`. Users can skip a version. Argus never downloads or installs anything by itself, because the packages are not code-signed.
- **On GitHub.** People who click **Watch → Custom → Releases** on the repository get an e-mail or notification for each published release. The releases also have an Atom feed: `https://github.com/MattChung1110/argus-code-review/releases.atom`.

## If something goes wrong

- **A platform failed to build.** Fix it on `main`. Move the tag to the fixed commit, or bump the patch version, and push the tag again. The workflow uploads to the same draft, replacing files with the same name.
- **A published release is broken.** Publish a fixed patch version quickly. Edit the broken release's notes to point to the fix. Do not delete a published release that people may have downloaded.
