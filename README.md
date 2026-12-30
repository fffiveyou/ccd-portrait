# CCD Portrait

[中文说明](README.zh-CN.md) · **[Download Beta 5](https://github.com/fffiveyou/ccd-portrait/releases/download/v0.2.0-beta.5/ccd-portrait-v0.2.0-beta.5.zip)** · [Release and checksums](https://github.com/fffiveyou/ccd-portrait/releases/tag/v0.2.0-beta.5) · [Execution guide](EXECUTION.md) · [Contributor guide](AGENTS.md)

Plan a compact-camera portrait with direct flash, grain and soft light. Use the local Studio to choose the look, then decide whether to send the job to an image editor.

**Public beta v0.2.0-beta.5.** Studio previews the original photo and saves a JSON job. Producing a finished portrait requires a separate edit and review.

[![CCD Portrait Studio showing the public daylight source, nine controls and the export button](assets/studio.png)](assets/studio.png)

The screenshot uses the [synthetic daylight source](assets/daylight-source.png). See [three before-and-after pairs](#approved-synthetic-examples) for examples of completed edits.

## Local portrait studio

Extract the whole archive, including `assets/`. Use Python 3.10 or newer with Tk and a graphical desktop. Run these commands in your chosen environment from the project directory.

```sh
python -m pip install -r requirements.txt
python -B ccd.py studio
```

1. Click **选择原图** (`Ctrl+O`) to choose a photo. To try the bundled example, explicitly select `assets/daylight-source.png`. The initial preview alone cannot be exported.
2. Set scene, face handling, skin tone, CCD strength, flash, grain, softness, low-resolution feel and background darkening. **重置参数** restores the defaults.
3. Click **导出任务** (`Ctrl+S`) to export to a new file outside the project. This local step makes no uploads or paid requests.

| Face setting | What happens during editing |
| --- | --- |
| 常规 · Normal | Allows changes to lighting and skin tone. Inspect identity, hands and background before delivery. |
| 仅加颗粒 · Face grain | Locks original skin tone. Restore the reviewed region locally and apply the selected grain. |
| 保留原像素 · Pixel exact | Locks original skin tone. Restore and verify the protected pixels. Flash and softness stay outside that region. |

## Troubleshooting

- **The preview never changes.** Studio always shows the source. Export a job and follow the [execution guide](EXECUTION.md) for editing. For guidance alone, start with [SKILL.md](SKILL.md).
- **Export failed.** Select a real file and choose an unused output name. If the source changed, select it again. A failed open clears the previous preview while keeping the nine settings.
- **Upgrading.** Extract to a new directory. Keep photos, presets, jobs and outputs separately. See [revision inheritance](#private-presets-and-revision-inheritance) before carrying settings forward. Preserve frozen plans.
- **What costs money?** Actual editing may incur charges. Confirm image rights, provider and budget before uploading. OpenAI has limited live test evidence. Gemini has offline coverage only. See [verified scope](REPORT.md).

## Cost controls before paid work

Budget Agent conversation tokens separately from image API requests. Use an isolated configuration, start with one authorized pilot, reconcile its bill, and default to sequential execution with a settlement margin. Keep context and polling small; do not spend just to exhaust expiring credit. The image ledger does **not** cap all account or host-Agent spending, and reminders are not an automatic cutoff. See [cost and context controls](EXECUTION.md#cost-and-context-controls).

## Approved synthetic examples

All six images below depict fictional adults. Each pair uses the same scene source, with accepted normal-mode output. Full-resolution PNGs are bundled; [provenance](assets/provenance.json) records hashes, parameters and receipt/review fingerprints. Owner approval covers these examples, not real test photos. AI generation/editing is stochastic; local seeds reproduce local grain only.

| Scene | Synthetic source | Accepted CCD master |
|---|---|---|
| Indoor | ![Indoor source](assets/indoor-source.png) | ![Indoor CCD](assets/indoor-master.png) |
| Daylight | ![Daylight source](assets/daylight-source.png) | ![Daylight CCD](assets/daylight-master.png) |
| Night | ![Night source](assets/night-source.png) | ![Night CCD](assets/night-master.png) |

These examples use natural skin, high flash, dreamy softness, strong CCD and low-resolution feel, and local grain 0.3. Public light-grain default remains 0.6. Scene lighting differs; strict modes cannot reproduce these examples' face relighting inside the protected core.

To try a bundled source, set `original.png` in the existing commands to the full path of `assets/indoor-source.png`. Keep every job/output outside the skill. For Codex: “Use ccd-portrait on this indoor source; normal face preservation, natural skin, high flash, dreamy softness, strong low-resolution feel, grain 0.3.” The agent reads the actual image, uses the shared attempt state and available authorized editor, then performs numerical and dual-scale visual review. For the CLI, prepare the same controls with:

```powershell
python ccd.py prepare SOURCE.png JOB.json --face-mode normal --skin-tone natural --scene-mode indoor --flash-strength high --softness dreamy --ccd-strength strong --low-res-feel strong --grain-strength 0.3
```

Continue through the documented `workflow.py start/begin`, `openai_edit.py plan-edit/run`, `workflow.py attach/review` sequence. A prompt or prepared job alone is not a generated image. Fresh provider calls still need their own material/cost authorization. The public examples do not include private request receipts or real-photo inputs. MIT applies to code/documentation; example origin and rights notes are in provenance.json.

## Editing and development

[AI documentation index](llms.txt) · [Execution guide](EXECUTION.md) · [Package checks](AGENTS.md)

<details><summary>Advanced controls, providers, workflow, package checks and installation</summary>

## Portable guidance and optional execution

SKILL.md is the shared entry for any host. Chat-only hosts can provide a concrete editing guide; image-editing hosts can attempt normal preservation; strict modes additionally require local composition and verification. Agent names do not determine capability. Detailed commands are loaded only from [EXECUTION.md](EXECUTION.md).

`python image_api.py --provider openai ...` forwards existing commands unchanged. `--provider gemini` selects an experimental REST adapter with separate credentials, explicit provider-specific consent and its own budget policy/ledger. Gemini has offline contract tests only: no real provider/image-quality acceptance yet. Current Gemini support is limited to the documented 1K dimensions listed in EXECUTION.md; no silent resizing or provider fallback. Existing OpenAI frozen plans remain valid.

The Python CLI needs no Codex-specific runtime. A host must select an actual Python 3.10+ interpreter with Pillow and NumPy. WorkBuddy-specific installation was withdrawn at the user's request; it is not a current prerequisite or accepted integration. No new host is claimed tested. Before a live edit, verify tool availability, material permission and cost authorization.

## Environment and commands

Use Python 3.10+ with Pillow and NumPy. Tested on Windows with Python 3.12.14, Pillow 13.0.0 and NumPy 2.3.5; a fresh temporary venv also passed with NumPy 2.5.4. The dependency range is not a fully tested version matrix. In an explicitly approved project virtual environment install `Pillow numpy`. No global installation is needed. Source entrypoints require no package build. Install the complete folder as `~/.agents/skills/ccd-portrait` for a user-level Codex skill, or `.agents/skills/ccd-portrait` within a project. Do not overwrite an existing installation. On Windows this project was linked using a directory junction; the next turn listed the skill in the host catalog. A copied installation is an alternative, not a separately tested setup. Run the commands below from the installed skill folder, or invoke scripts by their full paths. Store all working files outside that folder. Native Agent invocation executed a real edit and rejected uncertain identity detail; discovery is not proof that every phrasing or output succeeds.

```powershell
python ccd.py prepare original.png job.json --face-mode normal --skin-tone brighter --scene-mode indoor
python ccd.py prepare original.png next.json --parent job.json --grain medium
python ccd.py finish original.png intermediate.png job.json output-v1 --jpeg
python ccd.py verify original.png intermediate.png job.json output-v1/master.png
python -B -m unittest -v test_ccd test_review test_budget_policy test_workflow
```

Prepare prints the editing prompt and writes an immutable job. It does not generate an intermediate. The agent uses a confirmed native image editor, or the API adapter below. References supplied directly must be supplied again using the same file hash; configured references can be resolved from the external private configuration. Finish implements local grain and optional low-resolution texture exactly once. Softness, flash, skin and overall CCD intensity are provider prompt controls. Auto scene is delegated to the visual editor; no local scene classifier is claimed.

For strict modes use `--face-mode face-grain` or `pixel-exact` at prepare, and `--mask core.png --reviewed` at finish. Masks are manually reviewed binary grayscale PNGs in the EXIF-oriented original coordinates. Both inputs must have identical dimensions and aligned geometry. Size changes require a corrected intermediate, not resizing the original face. Verify also takes `--mask core.png`. Grain-off is allowed in either mode. Local outcomes remain HUMAN_REVIEW_PENDING until the owner checks appearance.

Canonicalization converts embedded ICC to 8-bit sRGB once; untagged inputs are explicitly assumed sRGB. Outputs contain sRGB ICC and default to no EXIF; explicit capture-time retention is described below. Sensitive device/GPS metadata is removed. Calibration is relative to this frozen RGB baseline, not JPEG bytes. Read failures, invalid ICC, transparency, unsupported bit depth or bad masks stop processing. Same-size geometric drift requires visual review. The mask's anatomical coverage cannot be established by a pixel diff.

Output directories must be new. Each contains a canonical original, normalized intermediate, optional core, master PNG, optional share JPEG and qa.json. Verify independently recomputes expectations from the source/intermediate/job/mask and returns nonzero on any pixel mismatch. Exactness applies only to PNG. Keep these runs outside the public repository. A failure can leave a FAILED receipt and partial artifacts for diagnosis.

## Automatic mask drafts

`propose-mask` uses an existing local OpenCV frontal-face cascade. It downloads nothing and sends no image to an API. Select a trusted local Python executable containing OpenCV and an existing cascade XML:

```powershell
python ccd.py propose-mask original.png mask-draft --detector-python path/to/python.exe --model path/to/haarcascade_frontalface_default.xml
```

A single detected face produces core-proposal.png, coverage-preview.png and mask-proposal.json. The draft is an expanded rectangle, not anatomical segmentation. It aims to leave room around ears and bangs but cannot guarantee their coverage or detect touching fingers. Its confidence is NOT_CALIBRATED and its status is always DRAFT_REQUIRES_REVIEW. Check/correct it against the original, including hair, ears, face edges and occluding hands. If a required protected boundary is uncertain, obtain user confirmation before continuing. --reviewed still requires an actual alignment and coverage inspection.

Zero or multiple face candidates return exit 2 and MANUAL_MASK_REQUIRED, without making a core mask. Detector failure also returns 2 with a failure receipt; it does not invent a face region. Existing output directories are never overwritten. The record binds the original and detector-model hashes without including private paths. Local model files remain outside the public package and retain their own licenses.

The backend uses OpenCV's [CascadeClassifier API](https://docs.opencv.org/4.12.0/d1/de5/classcv_1_1CascadeClassifier.html). This machine's existing OpenCV 3.4.2 backend and cascade were exercised on a blank numerical image: it correctly requested manual masking instead of returning a false approval. No portrait detection/occlusion accuracy is claimed until authorized photos are tested.

## Private presets and revision inheritance

Place a JSON configuration outside this public skill directory and select it with `prepare --config path/to/private.json`, or set `CCD_PORTRAIT_CONFIG` once in the executing environment. Explicit --config wins over the environment. No private directory is searched automatically. Config files accept schema, parameters, optional reference, scenes and provider_priority; they cannot contain API keys.

```json
{
  "schema": 1,
  "parameters": {"skin_tone": "brighter", "grain": "light", "flash_strength": "high"},
  "scenes": {
    "indoor": {"parameters": {"softness": "medium"}},
    "daylight": {"parameters": {"flash_strength": "low"}, "reference": null},
    "night": {"parameters": {"flash_strength": "high"}}
  }
}
```

This optional example is a personal preference, not the public default. A section may set `reference` to a local filename relative to the config file; null disables a generic reference for that scene. Only the selected reference is read, never copied into the skill. Parameters follow explicit request > selected scene > private defaults > public defaults. Scene-specific presets require a resolved scene; with auto, the agent first inspects the image and passes the inferred indoor/daylight/night value, or uses the generic preset and leaves scene interpretation to the editor.

`--parent previous.json` inherits all frozen parameters, seed and reference, with only explicitly supplied parameters changed. Revisions do not reread preset defaults, even if the environment changes. Use --reference to replace the reference or --no-reference to remove it. A revision cannot combine --parent and --config; individual overrides avoid silently resetting a finished look.

Jobs retain config and reference hashes, never private filenames. plan-edit/run can resolve a configured reference using the same --config or environment setting; if that configuration changed, supply the exact frozen --reference explicitly. The adapter still verifies its file and RGB hashes, and its use still requires the applicable upload consent. A preset never grants upload or payment permission.

In strict modes the default/private-preset skin choice resolves to original. Explicit skin changes, or inherited normal-mode skin changes, conflict with strict protection and stop before creating a job; choose normal or explicitly --skin-tone original. Flash strength then applies to the surroundings only, with no new face/eye highlights. Old strict jobs whose skin_tone is not original must be prepared again explicitly.

## OpenAI adapter

The adapter now separates immutable, free request planning from a single authorized network call. The JSON plan binds model, explicit size, quality, prompt, job, original/reference file hashes and canonical upload pixels. Changing any of these requires an updated authorized plan. A plan alone never grants permission.

From a working directory outside the repository:

```powershell
# Prepare a fictional adult portrait; this command makes zero network calls.
python /path/to/ccd-portrait/openai_edit.py plan-generate indoor synthetic-plan.json --model gpt-image-2.5-sunburst
# After explicit consent and a verified cost estimate, run once:
python /path/to/ccd-portrait/openai_edit.py run synthetic-plan.json generate-auth.json budget.jsonl synthetic-run

python /path/to/ccd-portrait/ccd.py prepare synthetic-run/synthetic.png job.json --skin-tone brighter --flash-strength high --scene-mode indoor
python /path/to/ccd-portrait/openai_edit.py plan-edit synthetic-run/synthetic.png job.json edit-plan.json --model gpt-image-2.5-sunburst
python /path/to/ccd-portrait/openai_edit.py run edit-plan.json edit-auth.json budget.jsonl edit-run --original synthetic-run/synthetic.png --job job.json
python /path/to/ccd-portrait/ccd.py finish synthetic-run/synthetic.png edit-run/candidate.png job.json output-v1
```

Replace script paths for your installation. These model names are examples from the API documentation, not proof of account access. plan-generate supports indoor/daylight/night and does not accept photos; it creates a clean fictional BEFORE scene. Its default size is 1024x1536 and quality medium. The seed used in local grain does not make API generations deterministic.

plan-edit also accepts --reference. Run must receive the identical original, job and reference. Output size is frozen to the original's canonical dimensions; unsupported sizes stop without rescaling the face. This checkpoint supports explicit dimensions divisible by 16, 655,360–8,294,400 pixels, aspect ratios no larger than 3:1 and edges at most 3840. Model-specific restrictions may be stricter and need live validation. Arbitrary native photo dimensions are currently a limitation. No silent resize or auto output size is used.

Set OPENAI_API_KEY privately in the executing process environment. Never paste it into chat or put it in committed files. The authorization JSON is created outside the repository only after consent. Required fields:

- approved: true, provider: "openai".
- plan_sha256 and input_sha256 exactly as printed by the plan command.
- expires_at, a future timezone-aware ISO timestamp.
- round_id and task_id: stable identifiers; retries reuse the task ID.
- ledger: the absolute shared ledger path used by all generation, edit and retry calls.
- reserve_usd, task_limit_usd, round_limit_usd, total_limit_usd: positive decimal strings, in that ascending order, with project limit at most 15 unless bound to a later explicit remaining-credit policy described below.
- cost_basis: verified current estimate covering the selected model, explicit size/quality, text input, image input and image output, including uncertainty.

The approved round cap is checked across distinct tasks and across generation/edit operations. It cannot be increased after the first reservation. A project ceiling does not grant a new round of spending. Never change IDs, reset the ledger, or omit external paid calls to evade a limit. Legacy ledgers without schema 2 are rejected and require a manual audit.

Reservations are durably appended under an exclusive lock before network access. Failures and timeouts retain the entire reservation; no automatic retries or assumed refunds occur. At most three calls per task are permitted (initial + two reworks). Provider bytes, actual size, usage and a receipt are retained; wrong-sized output is FAILED and never silently accepted. Billing remains UNRECONCILED until checked against provider records; reservation arithmetic cannot guarantee final charges. Ledger files are operational controls, not tamper-proof accounting.

Runtime plans, receipts and user photos belong outside the public repository; only the six explicitly approved synthetic assets are bundled. The shared workflow below enforces bounded attempts and numeric/visual review records; it does not itself perform autonomous vision inference. A local mask draft helper is available with an explicitly selected OpenCV environment and model. Human style approval and geometry review still gate delivery.

Request construction follows the official [generation reference](https://developers.openai.com/api/reference/resources/images/methods/generate), [edit reference](https://developers.openai.com/api/reference/resources/images/methods/edit) and [cost guidance](https://developers.openai.com/api/docs/guides/image-generation), checked on 2026-11-09. Transport tests use mocks and do not establish live API success, model access or price bounds. MIT covers repository code and documentation, not sample-photo rights.

Softness also accepts `dreamy`: stronger optical diffusion with reduced microdetail and localized highlight haze. Revise with `--parent previous-job.json --softness dreamy` to inherit the remaining parameters and local grain seed. API generations are stochastic; identical settings do not guarantee identical facial lighting or pixels.

Strict recovery: `prepare --blend-profile wide` uses a broader outside-only transition for image and grain. It preserves all core pixels, inherits on revisions, and is stored in the job. Old jobs without this field use legacy blending. Inspect alignment and seams before --reviewed; widening alone cannot fix shifted anatomy. Retain more original content when necessary; never warp the original face.

For GPT Image 1.5 portrait edits, pass `openai_edit.py plan-edit ... --model gpt-image-1.5 --input-fidelity high`. Omission retains the provider low default for backward-compatible plans. High fidelity is frozen into the authorization hash and sent unchanged on execution; it costs more input tokens and does not guarantee identity or geometry. Other models/generation reject this optional setting. See https://developers.openai.com/api/reference/resources/images/methods/edit .

## Shared delivery review

After `finish` and visual inspection, both Agent and CLI use:

```sh
python review.py original.png intermediate.png job.json master.png visual.json delivery.json [--mask core.png]
```

`visual.json` must contain schema=1, reviewer (human or agent name), original_sha256 and master_sha256 (SHA-256 of the exact files), scales=["360px","native"], and checks. Checks must have exactly these keys: identity_expression, hands_and_occlusions, background_and_text, skin_and_flash, grain_softness, boundaries_and_seams. Each value is an object with status (pass/fail/uncertain) and a nonempty observation. For strict modes also supply mask_sha256 and mask_reviewed=true, only after reviewing that actual mask. Never fill all pass by default.

The command independently recomputes numeric expectations. Exit 0/DELIVERY_PASS requires both numeric equality and all six visual passes; exit 2/NOT_ACCEPTED means a completed review failed or remains uncertain. Invalid or stale review input stops without creating acceptance. Outputs cannot be overwritten. Visual entries are reviewer assertions, not automated image detection. This gate does not grant payment/publication authorization or enforce the provider retry ledger; use the existing bounded-attempt and budget controls before further calls. Run all tests with `python -B -m unittest -v test_ccd test_review`.

## Numeric grain control

Use `ccd.py prepare ... --grain-strength 0.3` for a finite local grain strength from 0 through 1.4. This overrides the named grain level; omitted values preserve the existing light=0.6 default. Revisions with `--parent` inherit the numeric override. An explicit named `--grain` resets an inherited numeric override unless a new `--grain-strength` is also supplied. Zero disables added local noise, not texture already present in the generated intermediate. For a controlled comparison, reuse the same original, intermediate and inherited seed; change only grain strength. Pixel-exact mode still excludes all added noise from the protected core.

## Remaining-credit authorization

The original fallback project ceiling is USD15. A later explicit user grant can replace it without resetting the ledger: keep an approved schema=1 JSON policy outside this public directory, containing provider=openai, expires_at (timezone required), ledger, baseline_entry_count, baseline_sha256, baseline_reserved_usd and remaining_spend_cap_usd. The baseline hash is `openai_edit.fingerprint(entries[:count])`, covering the full historical prefix. The effective project ceiling is baseline reservations plus the newly authorized remaining amount; all reservations after the prefix count against that amount. This is local reservation accounting, not an account balance lookup or bill reconciliation.

Each exact-plan authorization must include `budget_policy` (path) and `budget_policy_sha256` (exact file bytes SHA-256). Its existing total/round/task limits still apply and cannot exceed the grant. The first reservation pins the policy hash; later calls cannot omit or silently change it. Expired grants stop. Preserve original task IDs: a new grant does not reset the three-call ceiling. A user-authorized new experiment must not disguise an automatic retry of an exhausted task. Do not automatically switch back to the fallback budget.

Standing consent within its explicit provider/material/amount/deadline scope does not require repeated per-call user confirmation. It still requires binding each concrete plan and input hashes to that consent. A grant never authorizes private uploads, publication, top-ups, or spending merely to exhaust credit. Run all offline tests with `python -B -m unittest -q test_ccd test_review test_budget_policy`.

## Shared attempt workflow (Agent and CLI)

Use one persistent workflow for the original/task across both entry points. Keep its state and outputs outside the public repository. Do not create a new state or task ID to evade a failed task's limit. `start` refuses an existing state or an API task already present in the supplied budget ledger; historical tasks must retain their existing evidence and are not migrated by resetting counts.

```sh
python workflow.py start state.json original.png job.json --task-id portrait-001 --ledger budget.jsonl
python workflow.py begin state.json job.json --provider openai
# Prepare/bind authorization and run openai_edit.py with the SAME task ID and ledger.
python workflow.py attach state.json candidate.png attempt1 --receipt provider/receipt.json
# Inspect 360px and native views; write honest visual.json using review.py's schema.
python workflow.py review state.json visual.json
```

For a native Agent image tool, use `--provider agent-image-tool` at begin; attach its actual result without --receipt. Begin happens BEFORE the provider call and consumes an attempt even when the call fails. For an observed provider failure/cancellation use `workflow.py fail state.json --reason "actual reason"`. Do not mark an unobserved timeout failed while a provider process is still live. No automatic replay of an uncertain request.

`attach` runs the actual local PNG composition/checking pipeline. Strict modes require --mask and --reviewed after genuine coverage/alignment review. API candidates require a new receipt matching the frozen job, task, plan reservation, candidate bytes and shared ledger; older receipts without a job binding cannot be relabeled as new attempts. The review gate recomputes numeric checks and requires all six visual assertions to pass.

READY -> GENERATING -> REVIEW_PENDING -> ACCEPTED / REWORK_ALLOWED / EXHAUSTED. Provider/local failures also lead to REWORK_ALLOWED or EXHAUSTED. Pending and accepted workflows reject another begin. A failed/uncertain review permits rework only while total attempts <3; at three, stop and retain rejected evidence. Parameter revisions may change style controls but must keep the same original and seed. The Agent chooses a correction from the recorded failure, prepares a child job, and repeats begin/provider/attach/review without asking again when existing consent covers it. User-requested new work must be distinguished from automatic retry; never reclassify retries merely to get more calls.

This module controls the shared local workflow, not the image service itself. It does not autonomously invoke a vision model or grant payment/upload/publication permission. Direct low-level commands remain available, so both entry-point instructions must actually use this state gate. Codex discovery and a real native-tool begin/edit/attach/review cycle have been observed. The cycle ended in EXHAUSTED after the identity check remained uncertain; that native task remains rejected. Subsequent API examples passed bounded per-scene review, without establishing general identity reliability. A crash may leave a pending attempt or lock; inspect the actual process and retained artifacts before recovery, never silently reset state.

Full offline suite: `python -B -m unittest -q test_ccd test_review test_budget_policy test_workflow`.

## Package preflight

Install the declared runtime dependencies with `python -m pip install -r requirements.txt` in an approved environment. The supported version ranges are dependency constraints, not a claim that every combination has been tested; the verified environment is Python 3.12.14 / Pillow 13.0.0 / NumPy 2.3.5.

Run `python -B release_check.py /outside/repository/audit.json`. This read-only audit checks an explicit package file allowlist, UTF-8 source syntax, basic plain Skill/MIT headers, bounded credential/private-path patterns, available runtime dependencies, and all `test_*.py` suites. It refuses to overwrite evidence or save it inside the public package. `--skip-tests` produces an incomplete result, never a package PASS.

PACKAGE_CHECK_PASS does not mean Beta-ready, complete privacy review, accurate face segmentation, user style acceptance or permission to publish. The report includes per-file SHA-256 and checks outside its scope. Six synthetic images are checked against exact approved hashes, format and metadata; provenance is checked for matching file hashes. Git history, all possible secrets and legal rights are not exhaustively audited. New legitimate package files must be deliberately added to the allowlist.

## Targeted revision notes

Use `python ccd.py prepare original.png next.json --parent job.json --revision-note "Preserve original cup printing and gaze"` to correct a specific defect without changing the style parameters. Notes inherit with parent; `--revision-note ""` clears the note. Maximum 2000 characters; invalid types/control bytes stop before job writing. The note is included in the frozen job and request prompt, so changing it changes the plan hash and requires a matching authorization. Face locks and existing attempt limits remain in force. Notes are sent to the provider: do not include credentials.

The audit field `not_evaluated_gates` lists checks outside this script's scope, not failed or still-pending project requirements. `readiness_assessment=NOT_EVALUATED` and conservative false approval flags mean this audit cannot confer readiness/publication. Consult current REPORT.md plus actual review/consent evidence; package text cannot grant approval.

## Optional capture time

Exports strip EXIF by default. Add `--keep-capture-time` to `ccd.py finish` or `workflow.py attach` only when the user wants to retain the original capture timestamp. This copies only DateTimeOriginal, SubSecTimeOriginal and OffsetTimeOriginal into PNG/JPEG. GPS, camera model/serial, maker notes and all other EXIF remain removed. No date is invented if missing; invalid date/offset/subseconds stop export. This is a local export choice, not an API prompt setting; it does not change working RGB pixels, the grain seed or strict-core checks. Canonical originals/intermediates remain metadata-clean.

## Provider priority (planning only)

External configuration may include `"provider_priority": [{"provider":"agent-image-tool"}, {"provider":"openai","model":"YOUR_VERIFIED_MODEL"}]`. Order determines preference among confirmed capabilities. Explicit `--provider`/`--model` overrides it; an unavailable explicit selection stops rather than falling through to another provider. Without configuration, only a confirmed native editor is considered; API models are never guessed.

Run `python ccd.py route --config private.json --available agent-image-tool --available openai:YOUR_VERIFIED_MODEL` after actually verifying the native tool accepts edits and the API/model is available. Repeat --available for each verified capability. The command is offline and trusts these attestations; a key or generation-only tool is not proof of editing support. Its JSON reports selection, configuration hash and `execution_authorized=false`. For an OpenAI result, use selected.model as `openai_edit.py plan-edit --model ...`, then obtain/bind the existing exact-plan, material and fee authorization before run. For native selection use the verified original-image edit tool. Both continue through the same workflow state; a route selection never starts a request, grants money/upload consent, resets retries or proves provider compatibility.

## Windows isolated installation recipe

After extracting/copying the complete code folder to a new user/project skill location, use the following from that installed folder. These commands create a project runtime and install dependencies; an agent must obtain resource approval first when required. They do not install into global Python or require activation/ExecutionPolicy changes. Python 3.12 must already be installed. A fresh temporary Windows venv installed the declared dependencies, passed pip check and all 112 then-current tests, and ran all four CLI help commands outside the package directory. Its 2,454 files / 82,686,126 bytes were removed after testing. Later showcase-audit tests are reported separately in REPORT.md.

```powershell
$skillDir = (Get-Location).Path # run once from the installed skill folder
$workDir = Join-Path $env:LOCALAPPDATA 'ccd-portrait-work'
New-Item -ItemType Directory -Force -Path $workDir | Out-Null
py -3.12 -m venv (Join-Path $workDir '.venv')
$python = Join-Path $workDir '.venv/Scripts/python.exe'
& $python -m pip install -r (Join-Path $skillDir 'requirements.txt')
& $python -B -m unittest discover -s $skillDir -p 'test_*.py' -q
Set-Location $workDir
& $python (Join-Path $skillDir 'ccd.py') --help
```

For every remaining example, invoke the script through `$skillDir` and Python through `$python` while staying in `$workDir`; relative image/job/output paths refer to that work directory. For example: `& $python (Join-Path $skillDir "ccd.py") prepare original.png job.json --scene-mode indoor`. Do not create jobs, authorizations or output images inside the skill/release directory. The candidate ZIP contains code, documentation and only the six approved synthetic example images; it includes no runtime, API key, real/personal photo, private configuration or model weights. Dependencies remain under their respective licenses.

### Background darkening

`ccd.py prepare original.png job.json --background-darkening medium` accepts `off` (default), `light`, `medium`, or `strong`. It asks the image editor for lower ambient/background brightness with a coherently flash-lit subject. It preserves daylight and scene content; it is a qualitative prompt, not a measured exposure change. Normal mode can fill deep face/hat and body shadows without flattening skin. Strict modes leave protected pixels unchanged. Skin, flash, grain and softness remain separate. Configs and parent revisions support the setting; `off` explicitly resets it. Old jobs without it remain valid without rewriting old prompts or plans.

API receipts now record UTC start/end timestamps and monotonic `network_seconds`, `provider_seconds`, and `run_seconds`. Network time includes upload, service wait and response download; it cannot isolate server generation time. Preparation, local processing, preview construction and human/agent review must be timed separately.

</details>
