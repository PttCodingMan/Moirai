# Releasing

Part of the [Plyline](../README.md) docs.

A release is a version of `beta` sent into `main` with a higher `VERSION` in `src/plyline/__init__.py`. The release workflow then tags it `v<VERSION>` and publishes a GitHub release, and users install it by that tag.

## Before

1. `VERSION` is raised, without a `.dev` suffix: the workflow releases whatever `VERSION` reaches `main`. If users have to do anything by hand to update, [Moving from the scripts](upgrading.md) or the release notes say what.
2. CI passed on the `beta` commit you send. `tests-passed` covers the tests on Ubuntu with Python 3.9, macOS and Windows, the playground's tests, and installing the package.
3. When the release changes how `plyline` talks to a remote (pushes, fetches, the refs under `refs/plyline/`), run the flow once against a real one, such as `plyline-flow/Plyline-e2e`: two tasks from two clones waiting at once, one of them conflicting, then `plyline list` and `plyline deliver`.

## Sending it

Open a pull request from `beta` into `main` and merge it with a merge commit. A squash would make the two branches diverge, and the next release would conflict. `tests-passed` refuses a pull request into `main` with commits `beta` doesn't have.

## After

Install the release as a user does, in a throwaway place:

```bash
export UV_TOOL_DIR=$(mktemp -d) UV_TOOL_BIN_DIR=$(mktemp -d)
uv tool install git+https://github.com/plyline-flow/Plyline@v<VERSION>
"$UV_TOOL_BIN_DIR/plyline" --version
"$UV_TOOL_BIN_DIR/plyline" rules
```

`--version` prints the version just released.
