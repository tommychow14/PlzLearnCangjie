"""Offline Cantonese ASR: SenseVoice (yue) via sherpa-onnx + sounddevice.

Heavy imports (sherpa_onnx, sounddevice, numpy) are lazy so CLI --help /
--convert / unit tests work without them. Model is SenseVoiceSmall
fine-tuned on Cantonese (WenetSpeech-Yue), int8, downloads once
(~241 MB) from Hugging Face at a pinned revision, SHA-256 verified
per file. Audio never leaves the machine.
"""
import hashlib
import os
import tarfile
import threading
import urllib.request
from pathlib import Path

MODEL_NAME = "sensevoice-small-yue"
# jackuh02/WenetSpeech-Yue-ASR-ONNX, pinned revision (Tommy chose the
# Cantonese fine-tune over stock SenseVoice on 2026-12-30).
MODEL_REVISION = "2071548ac2b7db392984569f046df193061df496"
MODEL_BASE_URL = ("https://huggingface.co/jackuh02/WenetSpeech-Yue-ASR-ONNX"
                  f"/resolve/{MODEL_REVISION}/sensevoice-small-yue")
# filename -> (size bytes, sha256 from the publisher's SHA256SUMS)
MODEL_FILES = {
    "model.int8.onnx": (241161214,
                        "f3ff73c9b37a23f884935dcfa04260c98043ee97540ce8ffa5de5af8a635e866"),
    "tokens.txt": (315894,
                   "f449eb28dc567533d7fa59be34e2abca8784f771850c78a47fb731a31429a1dc"),
}
MODEL_SIZE = sum(size for size, _ in MODEL_FILES.values())
MODEL_URL = MODEL_BASE_URL + "/model.int8.onnx"
MODEL_SHA256 = MODEL_FILES["model.int8.onnx"][1]

DEFAULT_MODEL = "yue"
MODELS = {
    "yue": {
        "label": "SenseVoice-Yue 粵語微調版（預設，約 241 MB）",
        "dir_name": MODEL_NAME,
        "size": MODEL_SIZE,
    },
    "stock": {
        "label": "SenseVoice 原版（多語言，約 163 MB）",
        "dir_name": "sherpa-onnx-sense-voice-zh-en-ja-ko-yue-int8-2024-07-17",
        "size": 163002883,
        "archive_url": ("https://github.com/k2-fsa/sherpa-onnx/releases/"
                        "download/asr-models/sherpa-onnx-sense-voice-"
                        "zh-en-ja-ko-yue-int8-2024-07-17.tar.bz2"),
        "archive_sha256": ("7d1efa2138a65b0b488df37f8b89e3d91a60676e416f"
                           "515b952358d83dfd347e"),
    },
}


def model_info(choice=DEFAULT_MODEL):
    return MODELS.get(choice) or MODELS[DEFAULT_MODEL]
SAMPLE_RATE = 16000
MAX_SECONDS = 30


def default_model_dir(base=None, choice=DEFAULT_MODEL):
    base = Path(base) if base else Path(__file__).resolve().parent
    return base / "models" / model_info(choice)["dir_name"]


def model_ready(model_dir):
    d = Path(model_dir)
    return (d / "model.int8.onnx").exists() and (d / "tokens.txt").exists()


def sha256_file(path, chunk=1024 * 1024):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for block in iter(lambda: fh.read(chunk), b""):
            h.update(block)
    return h.hexdigest()


def _download_file(url, dest, size, sha256, progress=None, done_before=0,
                   total=MODEL_SIZE):
    part = dest.with_suffix(dest.suffix + ".part")
    req = urllib.request.Request(url, headers={"User-Agent": "PlzLearnCangjie/1.2"})
    done = 0
    try:
        with urllib.request.urlopen(req, timeout=60) as resp, \
                open(part, "wb") as out:
            while True:
                block = resp.read(1024 * 256)
                if not block:
                    break
                out.write(block)
                done += len(block)
                if progress:
                    progress(done_before + done, total)
    except Exception as exc:
        part.unlink(missing_ok=True)
        raise RuntimeError(f"model download failed: {exc}") from exc
    if done != size or sha256_file(part) != sha256:
        part.unlink(missing_ok=True)
        raise RuntimeError(
            f"model file {dest.name} failed size/SHA-256 verification")
    os.replace(part, dest)
    return done


def _download_stock_archive(model_dir, progress=None):
    info = MODELS["stock"]
    parent = model_dir.parent
    parent.mkdir(parents=True, exist_ok=True)
    archive = parent / (info["dir_name"] + ".tar.bz2")
    _download_file(info["archive_url"], archive, info["size"],
                   info["archive_sha256"], progress=progress,
                   total=info["size"])
    with tarfile.open(archive, "r:bz2") as tar:
        for member in tar.getmembers():  # guard against path traversal
            target = (parent / member.name).resolve()
            if not str(target).startswith(str(parent.resolve())):
                raise RuntimeError(f"unsafe path in model archive: {member.name}")
        tar.extractall(parent)
    archive.unlink(missing_ok=True)


def download_model(model_dir, progress=None, choice=DEFAULT_MODEL):
    """Download + verify the model files. progress(done,total) optional.

    Raises RuntimeError on size/SHA mismatch or network error.
    Returns Path of the model dir.
    """
    model_dir = Path(model_dir)
    if model_ready(model_dir):
        return model_dir
    if choice == "stock":
        _download_stock_archive(model_dir, progress=progress)
        if not model_ready(model_dir):
            raise RuntimeError("model extracted but files missing")
        return model_dir
    model_dir.mkdir(parents=True, exist_ok=True)
    done_before = 0
    for name, (size, sha256) in MODEL_FILES.items():
        dest = model_dir / name
        if dest.exists() and dest.stat().st_size == size \
                and sha256_file(dest) == sha256:
            done_before += size
            if progress:
                progress(done_before, MODEL_SIZE)
            continue
        done_before += _download_file(
            f"{MODEL_BASE_URL}/{name}", dest, size, sha256,
            progress=progress, done_before=done_before)
    if not model_ready(model_dir):
        raise RuntimeError("model downloaded but model.int8.onnx/tokens.txt missing")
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
        """samples: float32 mono numpy array in [-1, 1]. Returns raw text.

        300 ms silence is padded both ends: SenseVoice drops leading
        syllables when speech starts at sample zero.
        """
        recognizer = self.load()
        samples = pad_silence(samples, sample_rate=sample_rate)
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


def pad_silence(samples, seconds=0.3, sample_rate=SAMPLE_RATE):
    """Return samples with `seconds` of silence padded at both ends."""
    import numpy as np
    samples = np.asarray(samples, dtype=np.float32)
    pad = np.zeros(int(sample_rate * seconds), dtype=np.float32)
    return np.concatenate([pad, samples, pad])


class Recorder:
    """Microphone recorder with pre-roll (sounddevice, 16 kHz mono).

    While listening, the last `preroll_seconds` of audio are kept in a
    small in-memory ring buffer. begin_capture() starts a recording
    that already includes that pre-roll, so speech starting the instant
    the hotkey is pressed is not clipped by stream-open latency.
    Nothing is written to disk or sent anywhere.
    """

    def __init__(self, device=None, preroll_seconds=0.8):
        self.device = device
        self.preroll_samples = int(SAMPLE_RATE * preroll_seconds)
        self._ring = []        # recent chunks, trimmed to preroll
        self._ring_len = 0
        self._capture = None   # list while capturing, else None
        self._capture_len = 0
        self._stream = None
        self._lock = threading.Lock()

    # -- audio callback / test injection --------------------------------
    def _on_chunk(self, chunk):
        """chunk: 1-D float32 numpy array. Called from audio thread."""
        with self._lock:
            self._ring.append(chunk)
            self._ring_len += len(chunk)
            while self._ring_len > self.preroll_samples and len(self._ring) > 1:
                self._ring_len -= len(self._ring.pop(0))
            if self._capture is not None and \
                    self._capture_len < SAMPLE_RATE * MAX_SECONDS:
                self._capture.append(chunk)
                self._capture_len += len(chunk)

    def inject_chunk(self, chunk):
        """Feed a chunk as if from the mic (tests / simulation)."""
        import numpy as np
        self._on_chunk(np.asarray(chunk, dtype=np.float32))

    # -- stream lifecycle ------------------------------------------------
    def start_listening(self):
        """Open the mic stream and keep the pre-roll ring filled."""
        if self._stream is not None:
            return
        import sounddevice as sd  # lazy heavy import

        def callback(indata, frames, time_info, status):
            self._on_chunk(indata[:, 0].copy())

        stream = sd.InputStream(
            samplerate=SAMPLE_RATE, channels=1, dtype="float32",
            device=self.device, callback=callback)
        stream.start()
        self._stream = stream

    def stop_listening(self):
        if self._stream is not None:
            try:
                self._stream.stop()
                self._stream.close()
            finally:
                self._stream = None
        with self._lock:
            self._ring, self._ring_len = [], 0
            self._capture = None

    @property
    def listening(self):
        return self._stream is not None

    # -- capture ----------------------------------------------------------
    def begin_capture(self, include_preroll=True):
        """Start capturing; includes pre-roll unless disabled.

        Opens the stream first if needed (fallback when pre-roll is
        off or listening failed earlier).
        """
        if self._stream is None:
            self.start_listening()
        with self._lock:
            self._capture = list(self._ring) if include_preroll else []
            self._capture_len = sum(len(c) for c in self._capture)

    def end_capture(self):
        """Stop capturing and return float32 samples (may be empty)."""
        import numpy as np
        with self._lock:
            chunks, self._capture = self._capture or [], None
            self._capture_len = 0
        if not chunks:
            return np.zeros(0, dtype=np.float32)
        return np.concatenate(chunks).astype(np.float32)

    @property
    def recording(self):
        return self._capture is not None

    # -- legacy push-to-talk API ------------------------------------------
    def start(self):
        self.begin_capture(include_preroll=False)

    def stop(self):
        samples = self.end_capture()
        self.stop_listening()
        return samples


def list_input_devices():
    """[(index, name)] of input devices; [] if sounddevice unavailable."""
    try:
        import sounddevice as sd
        return [(i, d["name"]) for i, d in enumerate(sd.query_devices())
                if d.get("max_input_channels", 0) > 0]
    except Exception:
        return []
