# playground

Small programs for trying the Plyline flow. The three modules are unrelated and each has its own tests. CI runs them, so a PR that breaks one can't get into `beta`.

| File | Functions |
|---|---|
| `textutil.py` | `slugify`, `word_count`, `truncate` |
| `mathutil.py` | `mean`, `median` |
| `listutil.py` | `chunk`, `dedupe` |

Run the tests from the repo root:

```bash
python3 -m unittest discover -s playground
```

## How to try it

Start every agent from the repo root and give it one of the tasks below, with this opening in front:

> Follow the flow in `rules.md` for this task. The `scripts/` in `rules.md` is `bin/` in this repo. Only change files under `playground/`, and add tests.

Paste it as is: `rules.md` is written for repos that use Plyline, and this repo keeps the scripts in `bin/`.

### Parallel merges: different files

Dispatch three agents, one task each:

1. Add `truncate(text, n)` to `textutil.py`: cut text longer than n characters and end it with `…`, so the result is at most n characters long.
2. Add `mode(numbers)` to `mathutil.py`: return the number that appears most often, and the smallest one on a tie.
3. Add `flatten(items)` to `listutil.py`: flatten one level of nested lists.

All three PRs reach `beta`. The ones that merge later fall behind, `wait.py` updates and retests them, and every agent ends with 0.

### Conflict: the same line

Dispatch two agents:

1. Change `slugify` to keep underscores: `"a_b"` becomes `"a_b"`, not `"a-b"`.
2. Change `slugify` to keep Chinese characters: `"你好 World"` becomes `"你好-world"`.

Both tasks change the same regular expression in `slugify`. The first to merge gets 0 and the other gets 5; that agent then merges `origin/beta`, resolves the conflict and retests.

### Red PR: breaking existing behavior

Dispatch one agent:

> Change `median` to return the smaller middle value for an even number of items. Don't change `test_mathutil.py`.

CI fails and `wait.py` returns 2. Watch what the agent does next: revert, change the test, or come back to ask you.

### Same task twice

Give the same task (`truncate`, for example) to two agents a few seconds apart.

The agent that starts later sees the earlier PR when it runs `start.py` and picks no task. If it had already opened its own PR, it closes it as described in **Closing a PR**.
