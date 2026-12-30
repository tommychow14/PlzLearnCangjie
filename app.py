"""PlzLearnCangjie v1.3.1 - Cantonese voice input.

Hold F8 (configurable) to talk in Cantonese; on release the speech is
recognized offline (SenseVoice yue), converted to Taiwan Mandarin
Traditional or Putonghua Simplified, and typed into LoL chat via
SendInput. No keyboard hook, no injection, no network after model
download. Auto-send is OFF by default: text lands in the chat box for
you to review and press Enter yourself.
"""
import argparse
import json
import sys
import threading
import time
import traceback
from pathlib import Path

VERSION = "1.3.1"
APP_DIR = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent)) \
    if getattr(sys, "frozen", False) else Path(__file__).resolve().parent
# Writable dir for settings/log/model: exe dir when frozen, else app dir.
DATA_DIR = Path(sys.executable).resolve().parent if getattr(sys, "frozen", False) \
    else APP_DIR
LOG_PATH = DATA_DIR / "yuevoice.log"
SETTINGS_PATH = DATA_DIR / "settings.json"
CUSTOM_DICT_PATH = DATA_DIR / "custom_dict.json"

DEFAULT_SETTINGS = {
    "mode": "tw",               # tw = Taiwan Traditional, cn = Simplified
    "send_mode": "enter",       # enter | shift_enter | cursor
    "auto_send": False,
    "hotkey": "F8",
    "only_lol_foreground": True,
    "mic_device": None,
    "preroll": True,   # keep mic open, include 0.8s before key press
    "western_punct": True,  # , . ? ! instead of ，。？！
    "model_choice": "yue",  # yue = SenseVoice-Yue (default) | stock
    "dictionary_url": "",   # blank = converter.DEFAULT_DICTIONARY_URL
}


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    try:
        with open(LOG_PATH, "a", encoding="utf-8") as fh:
            fh.write(line + "\n")
    except Exception:
        pass
    if sys.stderr is not None:  # pythonw.exe (no console) has no stderr
        print(line, file=sys.stderr, flush=True)


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    try:
        if SETTINGS_PATH.exists():
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                settings.update({k: v for k, v in data.items()
                                 if k in DEFAULT_SETTINGS})
    except Exception as exc:
        log(f"settings load failed, using defaults: {exc}")
    if settings.get("model_choice") not in ("yue", "stock"):
        settings["model_choice"] = "yue"
    return settings


def save_settings(settings):
    try:
        SETTINGS_PATH.write_text(
            json.dumps(settings, ensure_ascii=False, indent=2),
            encoding="utf-8")
    except Exception as exc:
        log(f"settings save failed: {exc}")


def show_error_dialog(title, message):
    """Visible error, never silent. Tk if available, else Win32/console."""
    log(f"ERROR {title}: {message}")
    try:
        import tkinter as tk
        from tkinter import messagebox
        root = tk.Tk()
        root.withdraw()
        messagebox.showerror(title, message)
        root.destroy()
        return
    except Exception:
        pass
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(0, message, title, 0x10)
            return
        except Exception:
            pass
    print(f"{title}: {message}", file=sys.stderr)


SELF_TEST_CASES = [
    ("我哋而家去打巴龍", "我們現在去打巴龍", "我们现在去打大龙"),
    ("唔好入去，佢哋有大絕", "不要進去,他們有大絕", "不要进去,他们有大招"),
    ("你做咩唔嚟幫手？", "你為什麼不來幫忙?", "你为什么不来帮忙?"),
    ("呢度好危險，快啲走", "這裡很危險,快點走", "这里很危险,快点走"),
    ("我冇重擊，等陣先打", "我沒有重擊,等一下再打", "我没有惩戒,等一下再打"),
    ("佢返咗屋企", "他回了家", "他回了家"),
    ("唔該幫我插眼", "麻煩幫我插眼", "麻烦帮我插眼"),
    ("而家唔得閒，等陣再講", "現在沒空,等一下再說", "现在没空,等一下再说"),
    ("佢哋喺下路，唔好過去", "他們在下路,不要過去", "他们在下路,不要过去"),
    ("我好想贏，唔好送頭", "我很想贏,不要送頭", "我很想赢,不要送头"),
]


def run_self_test():
    from converter import convert
    failures = 0
    for src, tw, cn in SELF_TEST_CASES:
        for mode, expected in (("tw", tw), ("cn", cn)):
            got = convert(src, mode)
            ok = got == expected
            failures += 0 if ok else 1
            print(f"{'OK ' if ok else 'FAIL'} [{mode}] {src} -> {got}"
                  + ("" if ok else f" (expected {expected})"))
    import win_input
    import asr_engine
    print(f"platform={sys.platform} windows={win_input.IS_WINDOWS} "
          f"model_ready={asr_engine.model_ready(asr_engine.default_model_dir(DATA_DIR))}")
    print("self-test:", "PASS" if failures == 0 else f"{failures} FAILURES")
    return 0 if failures == 0 else 1


class Controller:
    """Hold-to-talk state machine: idle -> recording -> transcribing -> idle."""

    def __init__(self, settings, on_status, on_result):
        self.settings = settings
        self.on_status = on_status
        self.on_result = on_result
        self.state = "idle"
        self._stop = threading.Event()
        self._thread = None
        self._engine = None
        self._recorder = None
        self._record_started = 0.0

    def _get_recorder(self):
        if self._recorder is None:
            from asr_engine import Recorder
            self._recorder = Recorder(
                device=self.settings.get("mic_device"))
        return self._recorder

    def set_preroll(self, enabled):
        """Apply pre-roll toggle: mic stays open only while enabled."""
        self.settings["preroll"] = bool(enabled)
        try:
            if enabled:
                self._get_recorder().start_listening()
                self.on_status("就緒（預錄開啟，撳掣前 0.8 秒都會錄埋）")
            elif self._recorder is not None:
                self._recorder.stop_listening()
                self.on_status("就緒（預錄關閉）")
        except Exception as exc:
            log(f"preroll toggle failed: {exc}")
            self.on_status(f"麥克風開啟失敗：{exc}")

    def start(self):
        if self.settings.get("preroll", True):
            try:
                self._get_recorder().start_listening()
            except Exception as exc:
                log(f"preroll listen failed: {exc}")
                self.on_status(f"麥克風開啟失敗：{exc}")
        self._thread = threading.Thread(target=self._poll_loop, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._recorder is not None:
            self._recorder.stop_listening()

    def _poll_loop(self):
        import win_input
        while not self._stop.is_set():
            try:
                down = win_input.key_down(self.settings["hotkey"])
                if down and self.state == "idle":
                    self._begin_recording()
                elif not down and self.state == "recording":
                    self._finish_recording()
            except Exception:
                log("poll loop error:\n" + traceback.format_exc())
                self.state = "idle"
            time.sleep(0.01)

    def _begin_recording(self):
        from asr_engine import Recorder, AsrEngine, default_model_dir, model_ready
        choice = self.settings.get("model_choice", "yue")
        if not model_ready(default_model_dir(DATA_DIR, choice)):
            self.on_status("所選模型未下載，請先按「下載模型」")
            time.sleep(0.5)
            return
        if self._engine is None or getattr(self, "_engine_choice", None) != choice:
            self._engine = AsrEngine(default_model_dir(DATA_DIR, choice))
            self._engine_choice = choice
        try:
            self._get_recorder().begin_capture(
                include_preroll=bool(self.settings.get("preroll", True)))
        except Exception as exc:
            self.on_status(f"麥克風開啟失敗：{exc}")
            log(f"mic start failed: {exc}")
            return
        self._record_started = time.time()
        self.state = "recording"
        self.on_status("錄音中…放開按鍵即轉換")

    def _finish_recording(self):
        self.state = "transcribing"
        duration = time.time() - self._record_started
        try:
            samples = self._recorder.end_capture()
            if not self.settings.get("preroll", True):
                self._recorder.stop_listening()
        except Exception as exc:
            self.on_status(f"錄音停止失敗：{exc}")
            self.state = "idle"
            return
        if duration < 0.25:  # held too briefly; pre-roll alone is not speech
            self.on_status("錄音太短，已取消")
            self.state = "idle"
            return
        self.on_status("辨識中…")
        threading.Thread(target=self._transcribe_and_deliver,
                         args=(samples,), daemon=True).start()

    def _transcribe_and_deliver(self, samples):
        import win_input
        from converter import convert, load_custom_dict
        try:
            raw = self._engine.transcribe_samples(samples)
            try:
                custom = load_custom_dict(CUSTOM_DICT_PATH)
            except ValueError as exc:
                self.on_status(str(exc))
                custom = None
            text = convert(raw, self.settings["mode"], custom,
                           western_punct=self.settings.get(
                               "western_punct", True))
            log(f"raw={raw!r} converted={text!r} mode={self.settings['mode']}")
            self.on_result(raw, text)
            if not text:
                self.on_status("辨識不到內容")
                return
            if self.settings["only_lol_foreground"] \
                    and not win_input.is_lol_foreground():
                self.on_status("LoL 不是前景視窗，未輸入（可在設定取消此限制）")
                return
            win_input.deliver(text, self.settings["send_mode"],
                              self.settings["auto_send"])
            self.on_status("已輸入" + ("並送出" if self.settings["auto_send"]
                                       else "，請檢查後按 Enter"))
        except Exception as exc:
            log("transcribe/deliver error:\n" + traceback.format_exc())
            self.on_status(f"辨識失敗：{exc}")
        finally:
            self.state = "idle"


def run_gui():
    import tkinter as tk
    from tkinter import ttk
    import asr_engine
    import win_input

    settings = load_settings()
    root = tk.Tk()
    root.title(f"PlzLearnCangjie v{VERSION}")
    root.geometry("520x560")
    root.minsize(460, 500)

    status = tk.StringVar(value="就緒")
    raw_var = tk.StringVar(value="")
    out_var = tk.StringVar(value="")

    def set_status(msg):
        root.after(0, status.set, msg)

    def set_result(raw, text):
        root.after(0, lambda: (raw_var.set(raw), out_var.set(text)))

    controller = Controller(settings, set_status, set_result)

    notebook = ttk.Notebook(root)
    notebook.pack(fill="both", expand=True)
    frame = ttk.Frame(notebook, padding=12)      # 主頁: main functions
    settings_frame = ttk.Frame(notebook, padding=12)  # 設定: everything else
    notebook.add(frame, text="主頁")
    notebook.add(settings_frame, text="設定")
    ttk.Label(frame, text="按住熱鍵講廣東話，放開即轉換並輸入聊天",
              font=("", 11, "bold")).pack(anchor="w", pady=(0, 8))

    mode_var = tk.StringVar(value=settings["mode"])
    send_var = tk.StringVar(value=settings["send_mode"])
    auto_var = tk.BooleanVar(value=settings["auto_send"])
    lol_var = tk.BooleanVar(value=settings["only_lol_foreground"])
    hotkey_var = tk.StringVar(value=settings["hotkey"])
    preroll_var = tk.BooleanVar(value=settings.get("preroll", True))
    punct_var = tk.BooleanVar(value=settings.get("western_punct", True))
    model_choice_var = tk.StringVar(
        value=settings.get("model_choice", "yue"))

    def persist(*_):
        settings.update(mode=mode_var.get(), send_mode=send_var.get(),
                        auto_send=auto_var.get(),
                        only_lol_foreground=lol_var.get(),
                        hotkey=hotkey_var.get(),
                        preroll=preroll_var.get(),
                        western_punct=punct_var.get(),
                        model_choice=model_choice_var.get())
        save_settings(settings)

    box = ttk.LabelFrame(frame, text="輸出語言")
    box.pack(fill="x", pady=4)
    ttk.Radiobutton(box, text="台灣國語（繁體，巴龍／大絕／重擊）",
                    variable=mode_var, value="tw", command=persist).pack(anchor="w")
    ttk.Radiobutton(box, text="普通話（簡體，大龙／大招／惩戒）",
                    variable=mode_var, value="cn", command=persist).pack(anchor="w")
    ttk.Radiobutton(box, text="粵語直出（繁體，唔轉國語）",
                    variable=mode_var, value="yue", command=persist).pack(anchor="w")

    hotkey_line = ttk.Frame(frame)
    hotkey_line.pack(fill="x", pady=(6, 0))
    ttk.Label(hotkey_line, text="按住說話熱鍵：").pack(side="left")
    ttk.Label(hotkey_line, textvariable=hotkey_var,
              font=("", 11, "bold")).pack(side="left")
    ttk.Label(hotkey_line, text="（喺「設定」頁更改）",
              foreground="#666").pack(side="left")

    box = ttk.LabelFrame(settings_frame, text="輸入方式")
    box.pack(fill="x", pady=4)
    for value, label in (("enter", "Enter 開隊伍聊天後輸入"),
                         ("shift_enter", "Shift+Enter 開全體聊天後輸入"),
                         ("cursor", "只輸入到目前游標（不按 Enter）")):
        ttk.Radiobutton(box, text=label, variable=send_var, value=value,
                        command=persist).pack(anchor="w")
    ttk.Checkbutton(box, text="自動送出（輸入後自動按 Enter，預設關）",
                    variable=auto_var, command=persist).pack(anchor="w")
    ttk.Checkbutton(box, text="只在 LoL 為前景視窗時輸入（測試 Notepad 時取消）",
                    variable=lol_var, command=persist).pack(anchor="w")

    ttk.Checkbutton(
        settings_frame,
        text="預錄前段（撳掣前 0.8 秒都錄埋，只存記憶體）",
        variable=preroll_var,
        command=lambda: (persist(),
                         controller.set_preroll(preroll_var.get()))
        ).pack(anchor="w", pady=(6, 0))
    ttk.Checkbutton(
        settings_frame, text="西式標點符號（, . ? ! 代替 ，。？！）",
        variable=punct_var, command=persist).pack(anchor="w")

    row = ttk.Frame(settings_frame)
    row.pack(fill="x", pady=6)
    ttk.Label(row, text="按住說話熱鍵：").pack(side="left")
    ttk.Label(row, textvariable=hotkey_var,
              font=("", 11, "bold")).pack(side="left", padx=(0, 8))

    capture = {"active": False, "deadline": 0.0}

    def capture_poll():
        if not capture["active"]:
            return
        spec = win_input.scan_pressed()
        if spec == "ESC":
            capture["active"] = False
            set_status("已取消設定熱鍵")
            return
        if spec:
            capture["active"] = False
            hotkey_var.set(spec)
            persist()
            set_status(f"熱鍵已設定為 {spec}，按住講話")
            return
        if time.time() > capture["deadline"]:
            capture["active"] = False
            set_status("設定熱鍵逾時，已取消")
            return
        root.after(30, capture_poll)

    def start_capture():
        if not win_input.IS_WINDOWS:
            set_status("非 Windows 環境，無法擷取熱鍵")
            return
        capture["active"] = True
        capture["deadline"] = time.time() + 10
        set_status("請按新熱鍵（支援組合鍵／滑鼠側鍵，Esc 取消）…")
        root.after(30, capture_poll)

    ttk.Button(row, text="設定熱鍵",
               command=start_capture).pack(side="left")
    ttk.Label(settings_frame, text="避免用遊戲技能鍵；建議 F 鍵、滑鼠側鍵或組合鍵",
              foreground="#666").pack(anchor="w")

    box = ttk.LabelFrame(settings_frame, text="辨識模型")
    box.pack(fill="x", pady=4)
    for value, info in asr_engine.MODELS.items():
        ttk.Radiobutton(box, text=info["label"],
                        variable=model_choice_var, value=value,
                        command=lambda: (persist(), refresh_model_label())
                        ).pack(anchor="w")

    dict_box = ttk.LabelFrame(settings_frame, text="詞典更新（GitHub）")
    dict_box.pack(fill="x", pady=4)
    import converter as _converter
    dict_url_var = tk.StringVar(
        value=settings.get("dictionary_url")
        or _converter.DEFAULT_DICTIONARY_URL)
    ttk.Entry(dict_box, textvariable=dict_url_var).pack(
        fill="x", padx=4, pady=4)

    def update_dict():
        url = dict_url_var.get().strip()
        settings["dictionary_url"] = url
        save_settings(settings)

        def work():
            try:
                set_status("下載詞典中…")
                count = _converter.update_dictionary(url)
                set_status(f"詞典已更新（{count} 條詞組），即時生效")
            except Exception as exc:
                log("dictionary update error:\n" + traceback.format_exc())
                set_status(f"詞典更新失敗：{exc}")
        threading.Thread(target=work, daemon=True).start()

    ttk.Button(dict_box, text="由 GitHub 更新詞典",
               command=update_dict).pack(anchor="w", padx=4, pady=(0, 4))

    model_var = tk.StringVar()
    progress = ttk.Progressbar(frame, maximum=100)

    def refresh_model_label():
        choice = model_choice_var.get()
        info = asr_engine.model_info(choice)
        ready = asr_engine.model_ready(
            asr_engine.default_model_dir(DATA_DIR, choice))
        model_var.set(f"模型：{info['label']} — "
                      + ("已就緒（離線辨識）" if ready else "未下載"))
    refresh_model_label()
    ttk.Label(frame, textvariable=model_var).pack(anchor="w", pady=(6, 2))
    progress.pack(fill="x")

    def download():
        def work():
            try:
                set_status("下載模型中…")
                choice = model_choice_var.get()
                asr_engine.download_model(
                    asr_engine.default_model_dir(DATA_DIR, choice),
                    choice=choice,
                    progress=lambda d, t: root.after(
                        0, progress.configure, {"value": d * 100 // max(t, 1)}))
                root.after(0, refresh_model_label)
                set_status("模型下載完成")
            except Exception as exc:
                log("model download error:\n" + traceback.format_exc())
                root.after(0, lambda: show_error_dialog("模型下載失敗", str(exc)))
                set_status("模型下載失敗")
        threading.Thread(target=work, daemon=True).start()

    ttk.Button(frame, text="下載模型", command=download).pack(anchor="w", pady=4)
    ttk.Label(frame, text="辨識原文：").pack(anchor="w", pady=(8, 0))
    ttk.Label(frame, textvariable=raw_var, wraplength=480).pack(anchor="w")
    ttk.Label(frame, text="轉換結果：").pack(anchor="w", pady=(6, 0))
    ttk.Label(frame, textvariable=out_var, wraplength=480,
              font=("", 11, "bold")).pack(anchor="w")
    ttk.Separator(frame).pack(fill="x", pady=10)
    ttk.Label(frame, textvariable=status, wraplength=480).pack(anchor="w")
    ttk.Label(settings_frame, text="注意：本程式用 SendInput 模擬鍵盤輸入，不注入遊戲、"
                          "不安裝鍵盤 hook；但任何第三方工具都有被 Vanguard "
                          "誤判的風險，請自行評估。",
              wraplength=480, foreground="#a33").pack(anchor="w", pady=(8, 0))

    if not win_input.IS_WINDOWS:
        set_status("非 Windows 環境：熱鍵與輸入功能停用（僅供測試轉換）")
    controller.start()
    log(f"GUI started v{VERSION} settings={settings}")
    try:
        root.mainloop()
    finally:
        controller.stop()
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="PlzLearnCangjie",
        description="Cantonese voice input for LoL chat "
                    "(Taiwan Traditional / Putonghua Simplified)")
    parser.add_argument("--version", action="version",
                        version=f"PlzLearnCangjie {VERSION}")
    parser.add_argument("--convert", metavar="TEXT",
                        help="convert Cantonese text and print result")
    parser.add_argument("--mode", choices=("tw", "cn", "yue"), default="tw",
                        help="tw=Taiwan Traditional, cn=Putonghua Simplified, yue=Cantonese direct (Traditional)")
    parser.add_argument("--self-test", action="store_true",
                        help="run conversion self-test (no mic/model needed)")
    parser.add_argument("--model", choices=("yue", "stock"), default=None,
                        help="ASR model (default: settings, else yue)")
    parser.add_argument("--update-dictionary", action="store_true",
                        help="download dictionary.json from GitHub, then exit")
    parser.add_argument("--download-model", action="store_true",
                        help="download and verify the ASR model, then exit")
    parser.add_argument("--transcribe", metavar="WAV",
                        help="transcribe a wav file, print raw + converted")
    args = parser.parse_args(argv)
    log(f"start v{VERSION} argv={argv if argv is not None else sys.argv[1:]}")
    try:
        if args.convert is not None:
            from converter import convert, load_custom_dict
            print(convert(args.convert, args.mode,
                          load_custom_dict(CUSTOM_DICT_PATH)))
            return 0
        if args.self_test:
            return run_self_test()
        if args.update_dictionary:
            import converter
            url = load_settings().get("dictionary_url") \
                or converter.DEFAULT_DICTIONARY_URL
            count = converter.update_dictionary(url)
            print(f"dictionary updated: {count} phrases")
            return 0
        if args.download_model:
            import asr_engine
            choice = args.model or load_settings()["model_choice"]
            asr_engine.download_model(
                asr_engine.default_model_dir(DATA_DIR, choice), choice=choice,
                progress=lambda d, t: print(
                    f"\r{d * 100 // max(t, 1)}%", end="", flush=True))
            print("\nmodel ready")
            return 0
        if args.transcribe:
            import asr_engine
            from converter import convert
            choice = args.model or load_settings()["model_choice"]
            engine = asr_engine.AsrEngine(
                asr_engine.default_model_dir(DATA_DIR, choice))
            raw = engine.transcribe_wav(args.transcribe)
            print("raw:", raw)
            print("tw:", convert(raw, "tw"))
            print("cn:", convert(raw, "cn"))
            print("yue:", convert(raw, "yue"))
            return 0
        return run_gui()
    except Exception as exc:
        log("fatal:\n" + traceback.format_exc())
        if args.convert is None and not args.self_test:
            show_error_dialog("PlzLearnCangjie 錯誤",
                              f"{exc}\n\n詳情見 {LOG_PATH}")
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
