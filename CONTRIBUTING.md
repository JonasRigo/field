# Contributing to Field

The simplest useful contribution is a small example of a question where Field missed the right passage. Include the expected article title, the archive release and what the search actually returned. Use invented examples when the original question was personal.

## Run the tests without downloads of models or archives

Use the [Android installation](docs/install.md) through the bootstrap step. In **Debian**, run the following from the checkout. The development bootstrap may install packages online. The default tests use local fixtures.

```bash
cd /work/app
bash scripts/bootstrap-debian.sh --dev
source /opt/field-venv/bin/activate
python -m pytest -q
```

The two hardware tests skip by default. On an installation with the pinned assets, stop the managed model first, then opt in.

```bash
python -m field model stop
FIELD_ZIM_TEST=1 FIELD_MODEL_TEST=1 python -m pytest -q
```

For a retrieval-only run, set just `FIELD_ZIM_TEST=1`. Test files use the repository root for fixture paths. See the [architecture map](docs/architecture.md) for the code behind each stage.

## Measure a change

In the same Debian environment, choose the relevant evaluation. The answer run can take several minutes and saves public test output outside the checkout.

```bash
python scripts/evaluate.py
python scripts/evaluate.py --bench
python scripts/evaluate.py --answers > /work/state/evaluation.jsonl
python -m field model stop
```

Stop the server before `--bench`. Separate first-passage time from final-answer time. Report the archive, model, thread count, device and whether the server was already running. Inspect each claim against its cited passage. The [device report](docs/release.md) explains the limits of the sample. The original replay script was designed for the earlier two-excerpt evaluation.

## Before opening a pull request

- Keep archive retrieval usable when inference is unavailable. Test the failure path.
- Keep routine requests offline. Search, read and emergency mode must never start generation.
- Include a focused regression test with synthetic text. Keep private questions, logs, database files, keys, PDFs, models and archives out of patches.
- Update the relevant guide if commands or data handling change. Check `git diff --cached --check` and review the files you are about to share.

For a bug report, include a minimal command, expected behavior, actual behavior and relevant versions. Redact personal paths and any secrets. For sensitive reports, follow [SECURITY.md](SECURITY.md).
