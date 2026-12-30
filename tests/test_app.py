import hashlib
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import app
import asr_engine
import win_input


class TestWinInput(unittest.TestCase):
    def test_hotkey_choices_include_f8(self):
        self.assertIn("F8", win_input.HOTKEY_CHOICES)
        self.assertEqual(win_input.VK["F8"], 0x77)

    def test_non_windows_safe(self):
        if not win_input.IS_WINDOWS:
            self.assertFalse(win_input.key_down("F8"))
            self.assertEqual(win_input.type_text("你好"), 0)
            self.assertFalse(win_input.is_lol_foreground())
            self.assertEqual(win_input.foreground_title(), "")

    def test_lol_process_names(self):
        self.assertIn("league of legends.exe", win_input.LOL_PROCESSES)


class TestAsrEngine(unittest.TestCase):
    def test_model_constants(self):
        self.assertTrue(asr_engine.MODEL_URL.startswith(
            "https://github.com/k2-fsa/sherpa-onnx/releases/download/asr-models/"))
        self.assertEqual(len(asr_engine.MODEL_SHA256), 64)
        int(asr_engine.MODEL_SHA256, 16)  # valid hex

    def test_model_not_ready_empty_dir(self):
        with tempfile.TemporaryDirectory() as td:
            self.assertFalse(asr_engine.model_ready(td))

    def test_sha256_file(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "x.bin"
            p.write_bytes(b"abc")
            self.assertEqual(asr_engine.sha256_file(p),
                             hashlib.sha256(b"abc").hexdigest())


class TestApp(unittest.TestCase):
    def test_defaults(self):
        self.assertFalse(app.DEFAULT_SETTINGS["auto_send"])
        self.assertEqual(app.DEFAULT_SETTINGS["hotkey"], "F8")
        self.assertEqual(app.DEFAULT_SETTINGS["mode"], "tw")

    def test_version(self):
        self.assertEqual(app.VERSION, "1.0.3")

    def test_no_cmd_window_launcher(self):
        # Normal launch must use pythonw (no console window left open).
        root = Path(__file__).resolve().parent.parent
        bat = (root / "run.bat").read_text(encoding="utf-8")
        self.assertIn('start "" ".venv\\Scripts\\pythonw.exe" bootstrap.py', bat)
        vbs = (root / "PlzLearnCangjie.vbs").read_text(encoding="utf-8")
        self.assertIn("pythonw.exe", vbs)
        self.assertIn(", 0, False", vbs)  # hidden window style

    def test_cli_convert(self):
        self.assertEqual(
            app.main(["--convert", "我哋而家去打巴龍", "--mode", "cn"]), 0)

    def test_cli_self_test(self):
        self.assertEqual(app.main(["--self-test"]), 0)

    def test_settings_roundtrip_shape(self):
        s = app.load_settings()
        for key in app.DEFAULT_SETTINGS:
            self.assertIn(key, s)


class TestBatchFiles(unittest.TestCase):
    """cmd.exe: '(' inside echo in an if-block = parse error
    ('--- was unexpected at this time', seen on Tommy's machine).
    Batch files must also be CRLF."""

    def test_no_parens_in_echo_and_crlf(self):
        root = Path(__file__).resolve().parent.parent
        for bat in root.glob("*.bat"):
            data = bat.read_bytes()
            self.assertIn(b"\r\n", data, bat.name)
            self.assertNotIn(b"\n", data.replace(b"\r\n", b""), bat.name)
            for line in data.decode("utf-8").splitlines():
                stripped = line.strip()
                if stripped.lower().startswith("echo ") or \
                        stripped.lower() == "echo.":
                    self.assertNotIn("(", stripped, f"{bat.name}: {line}")
                    self.assertNotIn(")", stripped, f"{bat.name}: {line}")


class TestBootstrap(unittest.TestCase):
    """Crash must leave a log, even if app.py itself fails to run."""

    def test_crash_writes_log_and_returns_1(self):
        import types
        import bootstrap
        with tempfile.TemporaryDirectory() as td:
            log = Path(td) / "yuevoice.log"
            old_candidates = bootstrap.LOG_CANDIDATES
            old_app = sys.modules.get("app")
            fake = types.ModuleType("app")
            fake.main = lambda argv: (_ for _ in ()).throw(
                RuntimeError("boom-test"))
            bootstrap.LOG_CANDIDATES = [str(log)]
            sys.modules["app"] = fake
            try:
                self.assertEqual(bootstrap.main([]), 1)
            finally:
                bootstrap.LOG_CANDIDATES = old_candidates
                if old_app is not None:
                    sys.modules["app"] = old_app
            text = log.read_text(encoding="utf-8")
            self.assertIn("bootstrap start", text)
            self.assertIn("boom-test", text)


if __name__ == "__main__":
    unittest.main()
