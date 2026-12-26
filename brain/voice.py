"""Featherfall's voice: reads answers aloud, fully offline and free (Piper neural voice via sherpa-onnx).
About 20x faster than real time on a laptop CPU, so a sentence is ready in ~0.1 s.

Speaks sentence by sentence as answers stream in. Stops instantly on Esc / a new request.
While it speaks, the hands-free ears ignore the mic so Featherfall doesn't hear itself.
"""
import queue
import re
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
VOICE_DIR = HERE / "models" / "vits-piper-en_US-lessac-medium"


def available() -> bool:
    return (VOICE_DIR / "tokens.txt").exists()


class Voice:
    def __init__(self, speed: float = 1.15):
        self.speed = speed
        self.q: queue.Queue = queue.Queue()
        self.gen = 0                  # goes up on every stop(): older speech is dropped, new speech is not
        self.pending = 0              # things said but not finished yet
        self.spoken = []              # [(time, text)] what we said lately, to recognise our own echo
        self.duck_until = 0.0         # play quietly for a moment while you might be talking
        self.lock = threading.Lock()
        self.tts = None
        self.error = None
        threading.Thread(target=self._worker, daemon=True, name="voice").start()

    def _load(self):
        import sherpa_onnx
        d = VOICE_DIR
        model = next(d.glob("*.onnx"))
        cfg = sherpa_onnx.OfflineTtsConfig(
            model=sherpa_onnx.OfflineTtsModelConfig(
                vits=sherpa_onnx.OfflineTtsVitsModelConfig(model=str(model), tokens=str(d / "tokens.txt"),
                                                           data_dir=str(d / "espeak-ng-data")),
                num_threads=2),
            max_num_sentences=1)
        self.tts = sherpa_onnx.OfflineTts(cfg)

    @property
    def speaking(self) -> bool:
        return self.pending > 0 and not self.error

    def recent(self, seconds=12.0) -> str:
        """Everything it may still be heard saying (queued, playing, or just finished)."""
        now = time.monotonic()
        with self.lock:
            if not self.pending:
                self.spoken = [(t, x) for t, x in self.spoken if now - t < seconds]
            return " ".join(x for _, x in self.spoken)

    level = 0.0                                  # how loud it is speaking right now (the feather in the notch moves with it)
    hush = False                                 # a normal task: it's written on the screen, not spoken

    def say(self, text: str, always=False):
        text = re.sub(r"[*_`#]+", "", text or "").strip()
        if self.hush and not always and not text.endswith("?"):       # a question to you is always heard: it waits for your answer
            return
        if text and not self.error:
            with self.lock:
                self.pending += 1
                self.spoken.append((time.monotonic(), text.lower()))
                del self.spoken[:-12]
                self.q.put((self.gen, text))

    def stop(self):
        """Silence right now, and forget anything queued. A later say() can't bring old speech back."""
        with self.lock:
            self.gen += 1

    def duck(self, seconds=1.5):
        self.duck_until = time.monotonic() + seconds

    def wait_quiet(self, timeout=60.0):
        end = time.time() + timeout
        while self.speaking and time.time() < end:
            time.sleep(0.05)

    def _worker(self):
        try:
            self._load()
        except Exception as e:
            self.error = f"{type(e).__name__}: {e}"
            return
        import numpy as np
        import sounddevice as sd
        while True:
            gen, text = self.q.get()
            try:
                for sentence in re.split(r"(?<=[.!?])\s+", text):
                    if gen != self.gen:
                        break
                    audio = self.tts.generate(sentence, sid=0, speed=self.speed)
                    samples = np.asarray(audio.samples, dtype=np.float32)
                    if not len(samples) or gen != self.gen:
                        continue
                    out = sd.OutputStream(samplerate=audio.sample_rate, channels=1, dtype="float32", latency="low")
                    out.start()
                    try:
                        step = audio.sample_rate // 25          # 40 ms at a time, so stop feels instant
                        for i in range(0, len(samples), step):
                            if gen != self.gen:
                                out.abort()                     # throw away what's still in the sound card
                                break
                            gain = 0.2 if time.monotonic() < self.duck_until else 1.0
                            piece = samples[i:i + step] * gain
                            self.level = min(1.0, float(np.sqrt(np.mean(piece * piece))) * 6.5)
                            out.write(piece.reshape(-1, 1))
                        else:
                            out.stop()
                    finally:
                        out.close()
            except Exception as e:
                print(f"  (voice problem: {e})")
            finally:
                self.level = 0.0
                with self.lock:
                    self.pending -= 1
