"""Your own AI keys. They're kept in Windows' password store (Credential Manager), encrypted for your Windows account.
Never in a file of this folder, never in a log, never on GitHub, never sent to anyone but the company the key belongs to.
An environment variable with the same name (setx, like before) still wins.

    py keys.py --forget     removes them from this PC
"""
import os
import sys

APP = "Featherfall"
NAMES = {"ANTHROPIC_API_KEY": "Claude", "GROQ_API_KEY": "Groq", "GEMINI_API_KEY": "Gemini"}
STARTS = {"ANTHROPIC_API_KEY": "sk-ant-", "GROQ_API_KEY": "gsk_"}
WIN = sys.platform == "win32"
_pretend = {}                                    # other systems (only for tests): just in memory


def _store():
    import ctypes
    from ctypes import wintypes

    class Cred(ctypes.Structure):
        _fields_ = [("Flags", wintypes.DWORD), ("Type", wintypes.DWORD), ("TargetName", wintypes.LPWSTR), ("Comment", wintypes.LPWSTR), ("LastWritten", wintypes.FILETIME),
                    ("BlobSize", wintypes.DWORD), ("Blob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", wintypes.DWORD), ("AttributeCount", wintypes.DWORD),
                    ("Attributes", ctypes.c_void_p), ("TargetAlias", wintypes.LPWSTR), ("UserName", wintypes.LPWSTR)]
    a = ctypes.WinDLL("advapi32", use_last_error=True)
    a.CredReadW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.POINTER(ctypes.POINTER(Cred))]
    a.CredWriteW.argtypes = [ctypes.POINTER(Cred), wintypes.DWORD]
    a.CredDeleteW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD]
    a.CredFree.argtypes = [ctypes.c_void_p]
    return ctypes, a, Cred


def read(name) -> str:
    if not WIN:
        return _pretend.get(name, "")
    ctypes, a, Cred = _store()
    p = ctypes.POINTER(Cred)()
    if not a.CredReadW(f"{APP}/{name}", 1, 0, ctypes.byref(p)):
        return ""
    try:
        return ctypes.string_at(p.contents.Blob, p.contents.BlobSize).decode("utf-16-le", "ignore").strip()
    finally:
        a.CredFree(p)


def save(name, value) -> bool:
    if name not in NAMES:
        return False
    if not WIN:
        _pretend[name] = value
        return True
    ctypes, a, Cred = _store()
    raw = value.encode("utf-16-le")
    blob = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    c = Cred(Type=1, TargetName=f"{APP}/{name}", Comment=f"{NAMES[name]} key for {APP}", BlobSize=len(raw), Blob=blob, Persist=2, UserName=APP)      # 2 = only on this PC, only for you
    return bool(a.CredWriteW(ctypes.byref(c), 0))


def forget(name) -> bool:
    if not WIN:
        return bool(_pretend.pop(name, ""))
    _, a, _ = _store()
    return bool(a.CredDeleteW(f"{APP}/{name}", 1, 0))


def load():
    """Puts the saved keys where the rest of the program looks for them. Returns the names of the companies there's a key for."""
    for name in NAMES:
        if not os.environ.get(name):
            try:
                if v := read(name):
                    os.environ[name] = v
            except Exception as e:
                print(f"(couldn't read the {NAMES[name]} key from Windows: {type(e).__name__})")
    return [company for name, company in NAMES.items() if os.environ.get(name)]


async def test(name, value) -> str:
    """"" = it works. Else what's wrong, in plain words. The key only goes to its own company."""
    import httpx
    value = value.strip()
    if any(c.isspace() for c in value) or len(value) < 20:
        return "That doesn't look like a whole key. Copy it again."
    if name in STARTS and not value.startswith(STARTS[name]):
        other = next((NAMES[n] for n, s in STARTS.items() if value.startswith(s)), "")
        return f"That's a {other} key." if other else f"A {NAMES[name]} key starts with {STARTS[name]}"
    try:
        async with httpx.AsyncClient(timeout=15) as c:
            if name == "ANTHROPIC_API_KEY":
                url, head = os.environ.get("FEATHERFALL_CLAUDE_URL", "https://api.anthropic.com"), {"x-api-key": value, "anthropic-version": "2023-06-01"}
                r = await c.get(f"{url}/v1/models", params={"limit": 100}, headers=head)
                if r.status_code == 200:
                    model = next((m["id"] for m in r.json().get("data", []) if "haiku" in m["id"]), "")
                    r = await c.post(f"{url}/v1/messages", headers=head, json={"model": model, "max_tokens": 1, "messages": [{"role": "user", "content": "hi"}]}) if model else r
                    if r.status_code == 400 and "credit" in r.text.lower():
                        return "The key is right, but there's no credit on the account yet. Add some under Billing, then press Save again."
            elif name == "GROQ_API_KEY":
                r = await c.get(os.environ.get("FEATHERFALL_GROQ_URL", "https://api.groq.com/openai/v1") + "/models", headers={"Authorization": f"Bearer {value}"})
            else:
                r = await c.get("https://generativelanguage.googleapis.com/v1beta/models", params={"pageSize": 1}, headers={"x-goog-api-key": value})
    except httpx.HTTPError:
        return "I can't reach the internet right now."
    if r.status_code in (401, 403) or r.status_code == 400:
        return f"{NAMES[name]} says this key isn't valid."
    return "" if r.status_code < 400 or r.status_code == 429 else f"{NAMES[name]} has a problem right now ({r.status_code}). Try again in a minute."


if __name__ == "__main__":
    if "--forget" in sys.argv:
        print("Removed: " + (", ".join(c for n, c in NAMES.items() if forget(n)) or "there was nothing saved"))
    else:
        print("Keys found for: " + (", ".join(load()) or "nobody yet. Start Featherfall, it asks for them."))
