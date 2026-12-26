"""Downloads the speech models (one time). They run on your PC, your voice never leaves it.
  py setup_models.py              what's needed to start: the fast ear (~70 MB kept)
  py setup_models.py --best       much better hearing: the strong ear and the small one that reads along (~760 MB kept)
  py setup_models.py --voice      the voice that reads answers aloud (~79 MB kept)
  py setup_models.py --all        all of the above
  py setup_models.py --accurate   another fast ear, better with accents but heavier on the processor (~480 MB kept)
"""
import shutil
import ssl
import sys
import tarfile
import urllib.request
from pathlib import Path

MODELS = Path(__file__).parent / "models"
FROM = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
# name, group on the download page, what is kept (None = everything), what it's for, size of the download
FAST = ("sherpa-onnx-streaming-zipformer-en-2023-06-26", "asr-models", ("tokens.txt", ".int8.onnx"), "the fast ear", 310)
BEST = ("sherpa-onnx-nemo-parakeet-unified-en-0.6b-int8-non-streaming", "asr-models", ("tokens.txt", ".onnx", ".weights"), "the strong ear", 501)
SMALL = ("sherpa-onnx-nemo-parakeet_tdt_ctc_110m-en-36000-int8", "asr-models", ("tokens.txt", ".onnx"), "the small ear that reads along", 104)
VOICE = ("vits-piper-en_US-lessac-medium", "tts-models", None, "the voice", 67)
ACCURATE = ("sherpa-onnx-nemo-streaming-fast-conformer-transducer-en-80ms", "asr-models", ("tokens.txt", ".onnx"), "the accent-friendly fast ear", 450)
OLD = "sherpa-onnx-nemo-parakeet-tdt-0.6b-v2-int8"


def trust():
    """A new Windows may not know the certificate of the download page yet: the list that comes with the packages counts too."""
    try:
        import certifi
        c = ssl.create_default_context()
        c.load_verify_locations(certifi.where())
        urllib.request.install_opener(urllib.request.build_opener(urllib.request.HTTPSHandler(context=c)))
    except (ImportError, OSError, ssl.SSLError):
        pass


def get(model) -> bool:
    name, group, keep, what, size = model
    target = MODELS / name
    if whole(target) and not (target / ".unfinished").exists():
        print(f"✓ {what}: already installed")
        return True
    MODELS.mkdir(exist_ok=True)
    if (free := shutil.disk_usage(MODELS).free / 1e6) < size * 2.6 + 300:
        print(f"✗ {what}: needs about {size * 2.6 + 300:.0f} MB of free space for a moment, this disk has {free:.0f} MB")
        return False
    archive = MODELS / f"{name}.tar.bz2"
    print(f"Downloading {what} ({size} MB)…")
    seen = [-1]

    def progress(blocks, block, total):
        done = min(blocks * block, total)
        if total > 0 and int(done / 5e6) != seen[0]:
            seen[0] = int(done / 5e6)
            print(f"\r  {done / 1e6:6.0f} of {total / 1e6:.0f} MB  [{'#' * int(28 * done / total):<28}]", end="", flush=True)
    for again in range(3):
        try:
            urllib.request.urlretrieve(f"{FROM}/{group}/{name}.tar.bz2", archive, progress)
            break
        except Exception as e:
            print(f"\n  (the download broke: {str(e)[:90]}{'. Trying again…' if again < 2 else ''})")
    else:
        archive.unlink(missing_ok=True)
        return False
    print("\n  unpacking…")
    target.mkdir(exist_ok=True)
    (target / ".unfinished").touch()
    try:
        with tarfile.open(archive, "r:bz2") as tar:
            for m in tar:
                parts = m.name.removeprefix("./").split("/")             # some of them are packed as ./name/file
                if len(parts) < 2 or not m.isfile() or keep and not (len(parts) == 2 and parts[1].endswith(keep)):
                    continue
                m.name = "/".join(parts[1:])
                try:
                    tar.extract(m, target, filter="data")
                except TypeError:  # older Python without extraction filters
                    tar.extract(m, target)
    except (OSError, tarfile.TarError, EOFError) as e:
        print(f"✗ {what}: couldn't unpack it ({str(e)[:90]}). Run this again.")
        archive.unlink(missing_ok=True)
        return False
    archive.unlink()
    if not whole(target):
        print(f"✗ {what}: the download is there, but files are missing in it. Please report this.")
        return False
    (target / ".unfinished").unlink()
    print(f"✓ {what} is installed")
    return True


def whole(target) -> bool:
    """A model without its word list or its network is no model."""
    return (target / "tokens.txt").exists() and any(target.glob("*.onnx"))


def main(flags):
    trust()
    want = [FAST, BEST, SMALL, VOICE] if "--all" in flags else ([BEST, SMALL] if "--best" in flags else []) + ([VOICE] if "--voice" in flags else []) + ([ACCURATE] if "--accurate" in flags else []) or [FAST]
    fine = all([get(m) for m in want])
    if BEST in want and fine and (MODELS / OLD).exists():
        print(f"\nThe strong ear from before isn't used any more. You can delete this folder to free 630 MB:\n  {MODELS / OLD}")
    print("\nDone." if fine else "\nNot everything worked. Run the same command again, it goes on where it stopped.")
    return fine


if __name__ == "__main__":
    for s in (sys.stdout, sys.stderr):
        if s:
            s.reconfigure(errors="replace")      # an old console may not know the tick
    sys.exit(0 if main(sys.argv[1:]) else 1)
