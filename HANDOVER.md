# PlzLearnCangjie — AI Handover

Windows desktop voice-input app (Python + Tkinter). User (Tommy) holds a
hotkey (default F8), speaks Cantonese, offline ASR transcribes, a local
dictionary converter rewrites Cantonese colloquial into Taiwan Mandarin
Traditional / Putonghua Simplified / Cantonese-direct (traditional chars),
and the result is typed into League of Legends chat via SendInput Unicode.
User does not know Cangjie input — hence the name. He communicates in
Traditional Chinese with Cantonese wording, short one-line briefs; treat a
brief as a commission, build + verify, state what is untested.

## Status: v1.3.1 (+ post-release README/dictionary-URL commit), 45 tests pass, 30 commits, 19 tags (v1.0.0–v1.3.1)

## Architecture
- `bootstrap.py` — earliest entry: log before app import, faulthandler,
  Win32 error dialog, exit 1 on fatal. Never fail silently.
- `app.py` — GUI (ttk.Notebook 主頁/設定）, settings.json, hotkey polling
  (GetAsyncKeyState, press-to-set capture incl. mouse side buttons),
  pre-roll ring buffer (mic stays open, 0.8s, memory-only), CLI:
  `--convert TEXT --mode tw|cn|yue`, `--self-test`, `--model yue|stock`,
  `--download-model`, `--update-dictionary`, `--transcribe WAV`.
- `asr_engine.py` — sherpa-onnx SenseVoice, language=yue. Two selectable
  models: SenseVoice-Yue fine-tune (default, HF
  jackuh02/WenetSpeech-Yue-ASR-ONNX pinned revision, int8 241MB,
  per-file SHA-256 verified) and stock SenseVoice (163MB tar.bz2,
  SHA-256 verified). Models download on first run into `models/`,
  not in repo/zip. Audio never leaves the PC.
- `converter.py` — Cantonese→Mandarin, local dictionary + regex only,
  no LLM. Single-pass longest-match (replacements never re-scanned).
  Pipeline: phrase dict → regex grammar （緊 reorder, 住 particle,
  sentence-final 未， double-了 dedupe) → mode terms/script
  (tw: s2t + lol_tw 巴龍/大絕/重擊； cn: t2s + lol_cn 大龙/大招/惩戒；
  yue: s2t only, no phrase conversion) → western punctuation (default
  on, toggleable) → tidy.
- `dictionary.json` — ALL correction data (~545 phrases incl. ASR
  mishearing fixes like 開大住→開大絕， 賽就多年→菜就多練； lol_tw/cn;
  s2t_overrides; s2t_keep; t2s 3,221 chars). Hot-reloads on mtime;
  broken JSON keeps last good data. `custom_dict.json` (user's own)
  has highest priority. Dictionary can update from GitHub:
  設定頁 URL + button, validated, .bak backup, atomic replace.
  Default URL points at the public repo
  github.com/tommychow14/PlzLearnCangjie (created 2026-12-30,
  deploy-key push of master + tags).
- `win_input.py` — SendInput KEYEVENTF_UNICODE char-by-char (LoL chat
  ignores paste). NO keyboard hook, NO injection, NO game memory
  access. Vanguard synthetic-input risk disclosed in README/GUI.
  Auto-send OFF default; only-type-when-LoL-foreground ON default.
- Packaging: `run.bat` (zero-config venv), `PlzLearnCangjie.vbs`
  (no-Cmd launcher), `run-debug.bat`, `build_exe.bat` (PyInstaller;
  note: builds app.py not bootstrap.py, pre-existing),
  `.github/workflows/build.yml`.

## Hard-won lessons (do not regress)
- .bat files: NO parentheses in echo lines inside if-blocks (cmd.exe
  parse error "這個時候不應有 ---"), keep CRLF. Regression test exists.
- s2t over-conversion to rare variants is a recurring bug class:
  核心裝→覈心裝， 集合→集閤， 玩→翫. Fix via s2t_keep / protective
  compounds in dictionary.json + regression test both modes.
- SenseVoice emits simplified chars; tw/yue modes normalize s2t.
  Variant collisions （說/説 both → 说） need s2t_overrides entries.
- Correction updates ship as dictionary.json alone when possible.
- Internal paths (settings.json, models/, yuevoice.log, .venv) kept
  across renames so updates are overwrite-files. App was renamed
  twice; git history rewritten so current name appears throughout.
  菜就多練 remains only as dictionary/test conversion vocabulary.

## Verified vs unconfirmed
- Verified on Linux: 45 unit tests, real SenseVoice-Yue download +
  transcription of Cantonese test WAVs, GUI on virtual display.
- User confirmed on Windows: app launches, recording works; reported
  clipped starts (fixed: pre-roll + 300ms padding) and recognition
  errors （落重擊/開大絕 misheard; dictionary workarounds added,
  raw ASR text for 落重擊 still unknown).
- Unconfirmed: SenseVoice-Yue on his machine, in-LoL typing,
  Vanguard behavior, custom hotkey capture, dictionary update
  end-to-end inside the app (repo + raw URL live since 2026-12-30).

## Next steps
1. DONE 2026-12-30: public GitHub repo
   github.com/tommychow14/PlzLearnCangjie created, deploy key
   (write access) added, master + tags pushed,
   DEFAULT_DICTIONARY_URL set to tommychow14. Dictionary fixes =
   push + user clicks update button.
2. Collect recognition errors as: spoken phrase / GUI 辨識原文 /
   converted output / expected output → add to dictionary.json
   phrases + tests, push.
3. Release procedure: bump version in app.py + README + tests
   (test asserts exact version string and launcher filename),
   run tests, commit + tag, zip 18 source files under
   PlzLearnCangjie/ (exclude .venv, models, __pycache__, .git,
   settings.json, logs), report size + SHA-256.
