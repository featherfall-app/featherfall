"""Streaming speech-to-text that runs fully on your PC (sherpa-onnx).
Words come out while you're still talking, which is what the predictor needs.

Two models:
  fast      zipformer, light on CPU, boosts command words (hotwords.txt)   [default]
  accurate  NVIDIA NeMo 80 ms, trained on many more voices and accents,
            shows words more often (~175 ms), uses ~4x more CPU
"""
from collections import deque
from pathlib import Path
import numpy as np
import sherpa_onnx

HERE = Path(__file__).parent
MODELS = {
    "fast": "sherpa-onnx-streaming-zipformer-en-2023-06-26",
    "accurate": "sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-80ms",
}
SAMPLE_RATE = 16000
# Silence padding used to squeeze out the last word: as small as each model allows (tested).
FLUSH_PAD = {"fast": 0.40, "accurate": 0.15}


def model_dir(name: str) -> Path:
    return HERE / "models" / MODELS[name]


def _hotwords_file() -> Path:
    """hotwords.txt plus the names of apps installed on this PC."""
    from apps import hotwords_for_apps
    words = [w.strip() for w in (HERE / "hotwords.txt").read_text().splitlines() if w.strip()]
    words += [w for w in hotwords_for_apps() if w not in words]
    out = HERE / "hotwords_runtime.txt"
    out.write_text("\n".join(words) + "\n")
    return out


def _recognizer(name: str, threads: int, backstop_silence: float):
    d = model_dir(name)
    if not (d / "tokens.txt").exists():
        flag = " --accurate" if name == "accurate" else ""
        raise FileNotFoundError(f"Speech model '{name}' not found in {d}. Run: py setup_models.py{flag}")
    common = dict(
        tokens=str(d / "tokens.txt"),
        num_threads=threads,
        sample_rate=SAMPLE_RATE,
        feature_dim=80,
        enable_endpoint_detection=True,
        rule1_min_trailing_silence=2.4,               # silence before anything was said
        rule2_min_trailing_silence=backstop_silence,  # safety net; the brain usually ends sooner
        rule3_min_utterance_length=20,
    )
    if name == "fast":
        tag = "epoch-99-avg-1-chunk-16-left-128.int8.onnx"
        return sherpa_onnx.OnlineRecognizer.from_transducer(
            encoder=str(d / f"encoder-{tag}"), decoder=str(d / f"decoder-{tag}"), joiner=str(d / f"joiner-{tag}"),
            decoding_method="modified_beam_search", max_active_paths=4,
            hotwords_file=str(_hotwords_file()), hotwords_score=2.5,
            modeling_unit="bpe", bpe_vocab=str(HERE / "assets" / "zipformer-bpe.vocab"),
            **common)
    return sherpa_onnx.OnlineRecognizer.from_transducer(
        encoder=str(d / "encoder.onnx"), decoder=str(d / "decoder.onnx"), joiner=str(d / "joiner.onnx"),
        decoding_method="greedy_search", **common)


class StreamingSTT:
    def __init__(self, model: str = "fast", threads: int = 2, backstop_silence: float = 1.0):
        self.model = model
        self.rec = _recognizer(model, threads, backstop_silence)
        self.reset()

    def reset(self):
        self.stream = self.rec.create_stream()
        self.last_text = ""
        self.quiet_s = 0.0                 # how long you've been silent, measured chunk by chunk
        self.levels = deque(maxlen=60)     # loudness of the last ~3 s, to learn your room's noise
        self.rms = 0.0
        self.audio = deque(maxlen=600)     # the last ~30 s of sound since reset, for the second pass
        self.stable_s = 0.0                # audio time since the words last changed
        self.chunks = 0                    # pieces of sound since reset

    @property
    def noise(self) -> float:
        if len(self.levels) < 4:
            return 0.004
        return float(np.percentile(self.levels, 15))   # the quiet moments = background noise

    @property
    def threshold(self) -> float:
        return max(0.004, self.noise * 2.2)

    def recording(self):
        return np.concatenate(list(self.audio)) if self.audio else np.zeros(0, dtype=np.float32)

    def keep_last(self, seconds: float):
        """Forget older sound (Featherfall's own voice before you cut in)."""
        n = int(seconds / 0.05)
        while len(self.audio) > n:
            self.audio.popleft()

    @property
    def pause_s(self) -> float:
        """How long you've paused. Loudness alone fails in noisy rooms, so "no new words" counts too."""
        return max(self.quiet_s, self.stable_s - 0.35)

    def feed(self, samples):
        """Feed float32 mono 16 kHz audio. Returns (text, changed, ended).
        Also updates self.quiet_s so the brain can end the turn early when it's confident."""
        self.rms = float(np.sqrt(np.mean(samples * samples))) if len(samples) else 0.0
        self.levels.append(self.rms)
        self.audio.append(samples)
        self.chunks += 1
        if self.rms < self.threshold:
            self.quiet_s += len(samples) / SAMPLE_RATE
        else:
            self.quiet_s = 0.0
        self.stream.accept_waveform(SAMPLE_RATE, samples)
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        text = self.rec.get_result(self.stream).strip().lower()
        changed = text != self.last_text
        self.stable_s = 0.0 if changed else self.stable_s + len(samples) / SAMPLE_RATE
        self.last_text = text
        ended = self.rec.is_endpoint(self.stream) and bool(text)
        return text, changed, ended

    def flush(self) -> str:
        """We decided you're done: squeeze out the last word without waiting for more audio."""
        self.stream.accept_waveform(SAMPLE_RATE, np.zeros(int(FLUSH_PAD[self.model] * SAMPLE_RATE), dtype=np.float32))
        self.stream.input_finished()
        while self.rec.is_ready(self.stream):
            self.rec.decode_stream(self.stream)
        self.last_text = self.rec.get_result(self.stream).strip().lower()
        return self.last_text
