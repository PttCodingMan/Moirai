# Releasing

Part of the [Plyline](../README.md) docs.

A release is a version of `beta` sent into `main` with a higher `VERSION` in `src/plyline/__init__.py`. The release workflow then tags it `v<VERSION>`, publishes a GitHub release and uploads the package to PyPI, which is where users install it from. The upload uses PyPI's trusted publishing for `release.yml` in the `pypi` environment, so the repo holds no PyPI token.

## Before

1. `VERSION` is raised, without a `.dev` suffix: the workflow releases whatever `VERSION` reaches `main`. PyPI takes each version once, so a release that went out wrong can only be fixed by a higher one. If users have to do anything by hand to update, [Moving from the scripts](upgrading.md) or the release notes say what.
2. CI passed on the `beta` commit you send. `tests-passed` covers the tests on Ubuntu with Python 3.9 and on Windows, the playground's tests, and installing the package. A push to `beta` that changes only `docs/` or `playground/README.md` doesn't run CI; the pull request into `main` still runs it on that commit.
3. When the release changes how `plyline` talks to a remote (pushes, fetches, the refs under `refs/plyline/`), run the flow once against a real one, such as `plyline-flow/Plyline-e2e`: two tasks from two clones waiting at once, one of them conflicting, then `plyline list` and `plyline deliver`.

## Sending it

Open a pull request from `beta` into `main` and merge it with a merge commit. A squash would make the two branches diverge, and the next release would conflict. `tests-passed` refuses a pull request into `main` with commits `beta` doesn't have.

## After

Install the release as a user does, in a throwaway place:

```bash
export UV_TOOL_DIR=$(mktemp -d) UV_TOOL_BIN_DIR=$(mktemp -d)
uv tool install plyline==<VERSION>
"$UV_TOOL_BIN_DIR/plyline" --version
"$UV_TOOL_BIN_DIR/plyline" rules
```

`--version` prints the version just released. If the upload to PyPI failed, rerun the release workflow: it skips the GitHub release and any file PyPI already has.
