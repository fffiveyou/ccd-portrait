# Working on CCD Portrait

Applies to this repository. Read [README.md](README.md) or [中文版](README.zh-CN.md) for the user flow. [SKILL.md](SKILL.md) guides portrait requests. Use [EXECUTION.md](EXECUTION.md) for exact commands and [REPORT.md](REPORT.md) for the limits of past evidence.

## Pick the smallest change

| Task | Start here | Verify |
| --- | --- | --- |
| Studio, settings, composition, pixel checks | `ccd.py` | `test_ccd.py` and a local Studio check with a public source |
| Provider routing and spend controls | `image_api.py`, `openai_edit.py`, `gemini_edit.py` | Offline provider tests and `test_budget_policy.py` |
| Attempt history and delivery review | `workflow.py` and `review.py` | `test_workflow.py` and `test_review.py` |
| Installation, documentation and packaging | Both READMEs, `release_check.py` | `test_portability.py`, `test_release_check.py` and package preflight |

Check the branch and local edits first. Preserve unrelated files. Keep both README languages aligned on options, export behavior, provider support and fees. Do not change public defaults, rewrite frozen plans or migrate private jobs just to update a guide.

## Keep processing local by default

- Use only the approved fictional adult fixtures in `assets/` for public examples. Keep personal photos, masks, job JSON, outputs, credentials, authorizations, costs and review evidence outside the checkout. Avoid printing their contents or paths.
- Studio previews the original and exports a new job. Never silently overwrite an existing job. If the source changes, require a fresh selection. A successful export provides no evidence of an edit.
- Tests use mocks. Before any live edit, confirm rights to the photo, the exact provider, consent to upload and the authorized spend. Never switch providers or reuse approval across services. Preserve separate ledgers and plan checks. Gemini has offline coverage only.
- Use the same task identity and ledger through the attempt workflow. Allow at most two automatic reworks after the first attempt. Stop on missing permission, an exhausted budget or a failed review.
- Strict modes require original skin tone, a reviewed mask, local restoration and PNG checks appropriate to the mode. Inspect both thumbnail and full size. Report failed checks and visual concerns separately.

## Verify in a clean copy

Use Python 3.10+ with `requirements.txt` installed in an environment outside the package. Tk and a display are needed for Studio. From the repository root run the smallest relevant suite first, for example `python -B -m unittest test_release_check -q`. For a package change the preflight runs full discovery, so a second full run is unnecessary.

```sh
python -B release_check.py ../ccd-audit-new.json
```

Use a fresh output name outside the repository. For a test-only run use `python -B -m unittest discover -s . -p "test_*.py" -q`. A skipped or failed test run cannot pass preflight.

- The allowlist is exact. Inspect additions before changing it. Reject stray files, personal metadata and private paths. The six portrait hashes must agree with `assets/provenance.json`. The Studio screenshot has a separate SHA-256 and geometry check. To refresh it, load `assets/daylight-source.png` in an isolated window and verify every visible field before updating the digest. Do not relax either check.
- Check links and images in both languages. Report the exact checks run and what remains untested. `PACKAGE_CHECK_PASS` covers local engineering checks only. It grants no consent for photo processing, billing or publishing.
- Publish only when requested. Stage named paths, inspect the diff and preserve previous release tags, manifests and archives.
