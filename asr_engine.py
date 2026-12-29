"""Offline Cantonese ASR: SenseVoice (yue) via sherpa-onnx + sounddevice.

Heavy imports (sherpa_onnx, sounddevice, numpy) are lazy so CLI --help /
--convert / unit tests work without them. Model downloads once (~163 MB)
from the official k2-fsa/sherpa-onnx GitHub release, SHA-256 verified.
Audio never leaves the machine.
"""
import hashlib
import os
import tarfile
import threading
import urllib.request
from pathlib import Path

MODEL_NAME = "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17"
MODEL_URL = ("https://github.com/k2-fsa/sherpa-onnx/releases/download/"
             f"asr-models/{MODEL_NAME}.tar.bz2")
MODEL_SHA256 = "7d1efa2138a65b0b488df37f8b89e3d91a60676e416f515b952358d83dfd347e"
MODEL_SIZE = 163002883
SAMPLE_RATE = 16000
MAX_SECONDS = 30


def default_model_dir(base=None):
    base = Path(base) if base else Path(__file__).resolve().parent
    return base / "models" / MODEL_NAME


def model_ready(model_dir):
    d = Path(model_dir)
    return (d / "model.int8.onnx").exists() and (d / "tokens.txt").exists()


def sha256_file(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def download_model(model_dir, progress=None):
    """Download + verify + extract the model. progress(done,total) optional.

    Raises RuntimeError on SHA mismatch (archive deleted) or network error.
    Returns Path of extracted model dir.
    """
    model_dir = Path(model_dir)
    if model_ready(model_dir):
        return model_dir
    parent = model_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    archive = parent / (MODEL_NAME + ".tar.bz2.part")
    req = urllib.request.Request(MODEL_URL, headers={"User-Agent": "PlzLearnCangjie/1.0"})
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, \
                open(archive, "wb") as out:
            total = int(resp.headers.get("Content-Length") or MODEL_SIZE)
            while True:
                block = resp.read(1024 * 256)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(done, total)
    except Exception as exc:
        archive.unlink(missing_ok=True)
        raise RuntimeError(f"model download failed: {exc}") from exc
    digest = sha256_file(archive)
    if digest != MODEL_SHA256:
        archive.unlink(missing_ok=True)
        raise RuntimeError(
            f"model SHA-256 mismatch: got {digest}, expected {MODEL_SHA256}")
    final_archive = parent / (MODEL_NAME + ".tar.bz2")
    os.replace(archive, final_archive)
    with tarfile.open(final_archive, "r:bz2") as tar:
        # Guard against path traversal in the archive.
        for member in tar.getmembers():
            target = (parent / member.name).resolve()
            if not str(target).startswith(str(parent.resolve())):
                raise RuntimeError(f"unsafe path in model archive: {member.name}")
        tar.extractall(parent)
    final_archive.unlink(missing_ok=True)
    if not model_ready(model_dir):
        raise RuntimeError("model extracted but model.int8.onnx/tokens.txt missing")
    return model_dir


class AsrEngine:
    """Lazy sherpa-onnx SenseVoice recognizer (language=yue, ITN on)."""

    def __init__(self, model_dir, num_threads=2):
        self.model_dir = Path(model_dir)
        self.num_threads = num_threads
        self._recognizer = None
        self._lock = threading.Lock()

    def load(self):
        with self._lock:
            if self._recognizer is not None:
                return self._recognizer
            if not model_ready(self.model_dir):
                raise RuntimeError(
                    "model not downloaded yet; use the download button first")
            import sherpa_onnx  # lazy heavy import
            self._recognizer = sherpa_onnx.OfflineRecognizer.from_sense_voice(
                model=str(self.model_dir / "model.int8.onnx"),
                tokens=str(self.model_dir / "tokens.txt"),
                num_threads=self.num_threads,
                use_itn=True,
                language="yue",
            )
            return self._recognizer

    def transcribe_samples(self, samples, sample_rate=SAMPLE_RATE):
        """samples: float32 mono numpy array in [-1, 1]. Returns raw text."""
        recognizer = self.load()
        stream = recognizer.create_stream()
        stream.accept_waveform(sample_rate, samples)
        recognizer.decode_stream(stream)
        return (stream.result.text or "").strip()

    def transcribe_wav(self, wav_path):
        """Transcribe a 16-bit PCM wav file (stdlib wave + numpy)."""
        import wave
        import numpy as np
        with wave.open(str(wav_path), "rb") as wf:
            rate = wf.getframerate()
            channels = wf.getnchannels()
            frames = wf.readframes(wf.getnframes())
        audio = np.frombuffer(frames, dtype=np.int16).astype(np.float32) / 32768.0
        if channels > 1:
            audio = audio.reshape(-1, channels).mean(axis=1)
        return self.transcribe_samples(audio, rate)


class Recorder:
    """Push-to-talk microphone recorder (sounddevice, 16 kHz mono float32)."""

    def __init__(self, device=None):
        self.device = device
        self._chunks = []
        self._stream = None
        self._lock = threading.Lock()

    def start(self):
        import sounddevice as sd  # lazy heavy import
        with self._lock:
            self._chunks = []

            def callback(indata, frames, time_info, status):
                with self._lock:
                    if sum(len(c) for c in self._chunks) < SAMPLE_RATE * MAX_SECONDS:
                        self._chunks.append(indata[:, 0].copy())

            self._stream = sd.InputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32",
                device=self.device, callback=callback)
            self._stream.start()

    def stop(self):
        """Stop and return float32 numpy samples (may be empty array)."""
        import numpy as np
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
        with self._lock:
            chunks, self._chunks = self._chunks, []
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32)

    @property
    def recording(self):
        return self._stream is not None


def list_input_devices():
    """[(index, name)] of input devices; [] if sounddevice unavailable."""
    try:
        import sounddevice as sd
        return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                if d.get("max_input_channels", 0) > 0]
    except Exception:
        return []
