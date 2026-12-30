"""Earliest-possible startup log + crash dialog, then run app.main().

Launchers (run.bat / PlzLearnCangjie.vbs / exe) point here, not app.py, so
even an import/syntax failure in app.py leaves a log and a visible error
instead of a silent pythonw exit. Keep this file dependency-free and
syntax-compatible with old Pythons.
"""
import os
import sys
import time
import traceback

HERE = os.path.dirname(os.path.abspath(__file__))
LOG_CANDIDATES = [
    os.path.join(HERE, "yuevoice.log"),
    os.path.join(os.environ.get("TEMP", HERE), "PlzLearnCangjie.log"),
]


def write_log(text):
    line = "%s %s\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text)
    for path in LOG_CANDIDATES:
        try:
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(line)
            return path
        except Exception:
            continue
    return None


def show_dialog(message):
    if sys.platform.startswith("win"):
        try:
            import ctypes
            ctypes.windll.user32.MessageBoxW(
                0, message, "PlzLearnCangjie 錯誤", 0x10)
            return
        except Exception:
            pass
    if sys.stderr is not None:
        print(message, file=sys.stderr)


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    log_path = write_log(
        "bootstrap start python=%s exe=%s argv=%r cwd=%s"
        % (sys.version.split()[0], sys.executable, argv, os.getcwd()))
    try:
        import faulthandler
        fh = open(LOG_CANDIDATES[0], "a", encoding="utf-8")
        faulthandler.enable(file=fh)  # native crashes land in the log too
    except Exception:
        pass
    try:
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        import app
        return app.main(argv)
    except BaseException as exc:  # noqa: BLE001 - must never die silently
        if isinstance(exc, SystemExit):
            raise
        write_log("bootstrap fatal:\n" + traceback.format_exc())
        show_dialog(
            "PlzLearnCangjie 啟動失敗：%s\n\n詳情見日誌：%s\n"
            "如日誌不存在，請執行 run-debug.bat 並截圖錯誤訊息。"
            % (exc, log_path or LOG_CANDIDATES[0]))
        return 1


if __name__ == "__main__":
    sys.exit(main())
