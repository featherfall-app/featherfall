"""Windows without its buttons: asks the system or the app itself, then reads back whether it really happened.

  Layers, most exact first:   1. here (files, Excel, volume, brightness, dark mode)
                              2. the app's buttons and boxes (uia.py)      3. a picture of the screen
Files: only inside your own Desktop, Documents, Downloads, Pictures, Music and Videos. Nothing is ever overwritten,
and "delete" always means the Recycle Bin. Everything here can be undone with "undo that".
"""
import atexit
import ctypes
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

import helper2
import winctl

WIN = sys.platform == "win32"
UNDO = []                          # [(time, what, function)]


def can_undo(seconds=180):
    return bool(UNDO) and time.monotonic() - UNDO[-1][0] < seconds


def undo():
    _, what, back = UNDO.pop()
    back()
    return f"undid: {what}"


def _undoable(what, back):
    UNDO.append((time.monotonic(), what, back))
    del UNDO[:-20]


# ---------- files ----------
def roots():
    out = {n: winctl.place(n.lower()) for n in ("Desktop", "Documents", "Downloads", "Pictures")}
    out.update({n: Path.home() / n for n in ("Music", "Videos")})
    return {k: v for k, v in out.items() if v.exists()}


def resolve(path, must=True):
    """'Desktop/homework' -> the real path. Forgiving about capitals and missing endings; None if outside your folders."""
    parts = [p for p in re.split(r"[\\/]+", str(path or "").strip().strip('"')) if p]
    if not parts or any(p in ("..", "~") or ":" in p for p in parts):
        return None
    rs = roots()
    root = next((k for k in rs if k.lower() == parts[0].lower()), None)
    here, rest = (rs[root], parts[1:]) if root else (rs.get("Desktop"), parts)
    for i, p in enumerate(rest):
        if here is None:
            return None
        nxt = here / p
        if not nxt.exists() and here.is_dir():
            low = p.lower()
            kids = list(here.iterdir())
            nxt = next((k for k in kids if k.name.lower() == low), None) or next((k for k in kids if k.stem.lower() == low), None) or nxt
        here = nxt
    if not any(here == r or r in here.parents for r in rs.values()):
        return None
    return here if here.exists() or not must else None


def short(p):
    for k, r in roots().items():
        if p == r or r in p.parents:
            return "/".join([k, *p.relative_to(r).parts])
    return p.name


def find(words, limit=8):
    """Files and folders whose names contain these words, newest first."""
    want = [w for w in re.findall(r"[a-z0-9]+", str(words).lower()) if w not in ("the", "my", "a", "file", "folder", "called", "named", "document")]
    hits, seen = [], 0
    for r in roots().values():
        for base, dirs, files in os.walk(r):
            deep = len(Path(base).relative_to(r).parts)
            dirs[:] = [d for d in dirs if not d.startswith((".", "$")) and d not in ("node_modules", "__pycache__", "venv")] if deep < 4 else []
            for n in dirs + files:
                seen += 1
                low = n.lower()
                if want and all(w in low for w in want):
                    p = Path(base) / n
                    try:
                        hits.append((len(re.findall(r"[a-z0-9]+", p.stem.lower())) == len(want), p.stat().st_mtime, p))
                    except OSError:
                        pass
            if seen > 40000:
                break
    hits.sort(key=lambda h: h[:2], reverse=True)
    return [h[2] for h in hits[:limit]]


def named_folder(text):
    """The folder of yours that is named in this sentence ("clean up purple zone"), as Desktop/Purple zone, or ""."""
    flat = lambda t: " " + " ".join(re.findall(r"[a-z0-9]+", str(t).lower())) + " "
    said, best = flat(text), ("", None)
    for k, r in roots().items():
        try:
            for d in [x for x in r.iterdir() if x.is_dir() and not x.name.startswith(".")][:400]:
                for e in [d] + ([x for x in d.iterdir() if x.is_dir() and not x.name.startswith(".")][:200] if k in ("Desktop", "Documents") else []):
                    n = flat(e.name)
                    if len(n) > 5 and n in said and len(n) > len(best[0]) and n.strip() not in ("pictures", "documents", "downloads", "music", "videos", "desktop", "folder", "files", "new folder"):
                        best = (n, e)
        except OSError:
            pass
    return short(best[1]) if best[1] else ""


def listing(where="Desktop", most=40):
    d = resolve(where)
    if not d or not d.is_dir():
        return ""

    def when(k):
        try:
            return -k.stat().st_mtime
        except OSError:
            return 0                         # an odd name or a dead shortcut: still list it, just don't trip over it
    kids = sorted((k for k in d.iterdir() if not k.name.startswith((".", "~$")) and k.name.lower() != "desktop.ini"), key=when)[:most]
    return ", ".join(k.name + ("/" if os.path.isdir(k) else "") for k in kids)


def _free(p):
    """A name nobody uses yet: 'notes.txt' -> 'notes 2.txt'"""
    q, i = p, 2
    while q.exists():
        q, i = p.with_name(f"{p.stem} {i}{p.suffix}"), i + 1
    return q


def recycle(p):
    if not WIN:
        shutil.move(str(p), str(p) + ".recycled")
        return not p.exists()

    class Op(ctypes.Structure):
        _fields_ = [("hwnd", ctypes.c_void_p), ("func", ctypes.c_uint), ("src", ctypes.c_wchar_p), ("dst", ctypes.c_wchar_p),
                    ("flags", ctypes.c_ushort), ("aborted", ctypes.c_int), ("maps", ctypes.c_void_p), ("title", ctypes.c_wchar_p)]
    src = ctypes.create_unicode_buffer(str(p) + "\0")             # a list that ends with two zeros
    op = Op(None, 3, ctypes.cast(src, ctypes.c_wchar_p), None, 0x0040 | 0x0010 | 0x0400 | 0x0004, 0, None, None)      # to the bin, no questions
    ctypes.windll.shell32.SHFileOperationW(ctypes.byref(op))
    return not p.exists()


def unbin(p):
    """Back out of the Recycle Bin."""
    if not WIN:
        shutil.move(str(p) + ".recycled", str(p))
        return p.exists()
    if not HELPER.ask({"do": "unbin", "path": str(p)}).get("ok"):
        raise OSError(f"{p.name} is still in the Recycle Bin: open it there and choose Restore")
    return True


def mine(p):
    """Is this path inside your own folders?"""
    p = Path(p)
    return any(r in p.parents for r in roots().values())


def _in(folder, names):
    """The file in this folder that carries one of these names (Windows may hide the ending)."""
    try:
        kids = [k for k in Path(folder).iterdir() if not k.name.startswith("~$")]
    except OSError:
        return None
    for n in names:
        for test in (lambda k: k.name.lower() == n.lower(), lambda k: k.stem.lower() == n.lower()):
            hit = [k for k in kids if test(k)]
            if len(hit) == 1:
                return hit[0]
    return None


def pointed():
    """The file or folder under your mouse, else the one you selected. (path, "mouse" | "selected") or (None, "")."""
    import uia
    at, got = winctl.pointer(), {}
    h, kind = winctl.window_at(*at) if at else (0, "")
    if kind in ("Progman", "WorkerW", "CabinetWClass") or winctl.window_at(*(at or (0, 0)))[1] == "":
        names = uia.READER.names_under(*at).result(timeout=2) if at and uia.READER and hasattr(uia.READER, "names_under") else []
        if kind in ("Progman", "WorkerW"):
            p = _in(roots()["Desktop"], names)
            if p:
                return p, "mouse"
    got = _list(HELPER.ask({"do": "folders"}, 5).get("open"))
    if kind == "CabinetWClass":
        here = [g for g in got if int(g.get("h") or 0) == int(h)]
        title = dict(winctl.list_windows()).get(h, "")
        here.sort(key=lambda g: str(g.get("name") or "-") not in title)            # several tabs: the one named in the title
        for g in here:
            p = _in(g["path"], names)
            if p:
                return p, "mouse"
    front = winctl.foreground_hwnd()
    for g in sorted(got, key=lambda g: int(g.get("h") or 0) != int(front or 0)):
        sel = _list(g.get("sel"))
        if len(sel) == 1 and (int(g.get("h") or 0) == int(front or 0) or g.get("path") == "desktop"):
            return Path(sel[0]), "selected"
    return None, ""


def open_with(p, app):
    """Your file in the program you named."""
    from apps import program
    exe = program(app)
    if not exe:
        return False, f"I can't open files with {app}"
    if p.suffix.lower() in BLOCKED:
        return False, f"{p.name} is a program: you must open that yourself"
    if WIN:
        os.startfile(exe, "open", f'"{p}"')
        end = time.monotonic() + 8
        while time.monotonic() < end:
            if any(p.stem.lower() in t.lower() for _, t in winctl.list_windows()):
                return True, f"opened {p.name} in {app}"
            time.sleep(.15)
        return False, f"{app} started, but I don't see {p.name} in it"
    return True, f"opened {p.name} in {app}"


def reveal(p):
    """Show the file in its folder, selected."""
    if WIN:
        subprocess.Popen(f'explorer /select,"{p}"')
    return True, f"{p.name} is in {short(p.parent)}"


BLOCKED = (".exe", ".msi", ".bat", ".cmd", ".ps1", ".vbs", ".js", ".scr", ".reg", ".com", ".hta", ".lnk")
PLAIN = (".txt", ".md", ".csv")


def file(do, path="", to="", text=""):
    """open, new, new_folder, move, copy, rename, delete, find, list. Returns (ok, what happened)."""
    if do == "list":
        got = listing(path or "Desktop", 30)
        return bool(got), f"in {path or 'Desktop'}: {got}" if got else f"{path or 'Desktop'} is empty or isn't there"
    if do == "new":
        d = resolve(re.sub(r"[^\\/]+$", "", str(path)) or "Desktop", must=False)
        name = winctl.safe_name(re.split(r"[\\/]", str(path))[-1], "")
        if not d or not name:
            return False, "that's outside your own folders" if name else "it needs a name"
        q = d / name
        if q.suffix.lower() not in PLAIN:
            q = q.with_name(q.name + ".txt")
        d.mkdir(parents=True, exist_ok=True)
        q = _free(q)
        q.write_text(str(text or to or ""), encoding="utf-8")
        _undoable(f"made {q.name}", lambda: recycle(q))
        return q.exists(), f"made {short(q)}"
    if do == "find":
        got = find(path or to)
        return bool(got), "found: " + ", ".join(short(g) for g in got) if got else f"no file called {path}"
    if do == "new_folder":
        d = resolve(path, must=False)
        if d in roots().values():                         # "make a folder on my desktop": one without a name yet
            d = _free(d / "New folder")
        if not d:
            return False, "that's outside your own folders"
        new = not d.exists()
        d.mkdir(parents=True, exist_ok=True)
        if new:
            _undoable(f"made {short(d)}", lambda: d.rmdir())
        return True, f"made the folder {short(d)}" if new else f"{short(d)} was already there"
    if re.match(r"\s*(?:[a-zA-Z]:|\\\\|/|~|%)", str(path)):
        return False, "that's outside your own folders"          # never "something with a similar name" instead
    p = resolve(path)
    if not p:
        name = re.split(r"[\\/]", str(path))[-1]
        want = {w for w in re.findall(r"[a-z0-9]+", re.sub(r"\.\w{2,4}$", "", name.lower())) if w not in ("the", "my", "a", "file", "folder")}
        got = find(name, 6)
        close = [g for g in got if want and want <= set(re.findall(r"[a-z0-9]+", g.stem.lower()))]      # whole words: "img0" is not "IMG0125A"
        if not close:
            return False, f"no '{path}' there" + (". Did you mean: " + ", ".join(short(g) for g in got[:4]) if got else "")
        got = close
        if do == "open" and got or len(got) == 1:
            p = got[0]
        else:
            return False, f"no '{path}' there" + (". Did you mean: " + ", ".join(short(g) for g in got) if got else "")
    if do != "open" and (p in roots().values() or p.is_junction() or p.is_symlink()):         # "My Pictures" inside Documents is a door to your real Pictures
        return False, f"{p.name} itself must stay where it is"
    if do == "open":
        if p.suffix.lower() in BLOCKED:
            return False, f"{p.name} is a program: you must open that yourself"
        if WIN:
            os.startfile(p)
        return True, f"opened {short(p)}"
    if do == "delete":
        if not recycle(p):
            return False, f"{p.name} is in use, close it first"
        _undoable(f"deleted {p.name}", lambda: unbin(p))
        return True, f"moved {short(p)} to the Recycle Bin"
    if do == "rename":
        name = winctl.safe_name(re.split(r"[\\/]", str(to))[-1], "")
        if not name:
            return False, "no new name given"
        q = p.with_name(name if p.is_dir() or Path(name).suffix.lower() == p.suffix.lower() else name + p.suffix)
        if q.exists() and q.name.lower() != p.name.lower():
            return False, f"there is already a {q.name}"
        p.rename(q)
        _undoable(f"renamed {p.name}", lambda: q.rename(p))
        return q.exists(), f"renamed {p.name} to {q.name}"
    if do in ("move", "copy"):
        to, new = str(to or "").rstrip("\\/ "), p.name
        last = re.split(r"[\\/]", to)[-1]
        if p.is_file() and p.suffix and Path(last).suffix.lower() == p.suffix.lower() and not ((there := resolve(to)) and there.is_dir()):
            new = winctl.safe_name(last, p.name)                 # "copy a.txt to Documents/b.txt": that's its new name, not a folder
            to = re.sub(r"[\\/]?[^\\/]+$", "", to) or short(p.parent)
        d = resolve(to, must=False)
        if not d:
            return False, "that's outside your own folders"
        if not d.exists():
            d.mkdir(parents=True)
        if not d.is_dir() or d == p or p in d.parents:
            return False, f"{to} isn't a folder it can go into"
        if do == "move" and d / new == p:
            return True, f"{p.name} is there already"
        q = _free(d / new)
        if do == "move":
            shutil.move(str(p), str(q))
            _undoable(f"moved {p.name}", lambda: shutil.move(str(q), str(p)))
        else:
            shutil.copytree(p, q) if p.is_dir() else shutil.copy2(p, q)
            _undoable(f"copied {p.name}", lambda: recycle(q))
        return q.exists(), f"{'moved' if do == 'move' else 'copied'} {p.name} to {short(q.parent)}" + (f" as {q.name}" if q.name != p.name else "")
    return False, f"unknown file action {do}"


# ---------- Office: talks to the program that's open, so every cell lands exactly ----------
# One small helper stays open and answers in a few hundredths of a second. Its script is fixed; what the AI or you say
# is only ever data (JSON), never code.
OFFICE = r"""
$ErrorActionPreference='Stop'
try { [Console]::OutputEncoding=New-Object Text.UTF8Encoding($false) } catch {}
function Get-App($q) {
  $app=$null
  try { $app=[Runtime.InteropServices.Marshal]::GetActiveObject($q.app+'.Application') } catch {}
  $left=$null
  if ($app) { $c= if ($q.app -eq 'Excel') { $app.Workbooks } elseif ($q.app -eq 'Word') { $app.Documents } else { $app.Presentations }; if ($c.Count -eq 0) { $left=$app; $app=$null } }   # maybe a hidden leftover: the real window first
  if (-not $app -and $q.hwnd) {
    # a program that just started isn't on Windows' list yet: ask its window for the object model, like screen readers do
    if (-not ('Om' -as [type])) { Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public static class Om { [DllImport("oleacc.dll")] static extern int AccessibleObjectFromWindow(IntPtr h, uint id, ref Guid g, [MarshalAs(UnmanagedType.IDispatch)] out object o); public static object Get(long h) { Guid g = new Guid("00020400-0000-0000-C000-000000000046"); object o; AccessibleObjectFromWindow(new IntPtr(h), 0xFFFFFFF0, ref g, out o); return o; } }' }
    $w=[Om]::Get([long]$q.hwnd); if ($w) { $app=$w.Application }
  }
  if (-not $app -and $left) { $app=$left; try { if (-not $app.Visible) { $app.Visible=-1 } } catch {} }
  if (-not $app) { throw 'not reachable yet' }
  return $app
}
function Texts($a) { $n=@(); foreach($x in $a.Cells){ if($n.Count -ge 60){ break }; $n+=[string]$x.Text }; return ,$n }
function Unbin($path) {
  $bin=(New-Object -ComObject Shell.Application).Namespace(10); $hit=$null
  foreach($i in $bin.Items()){ $f=[IO.Path]::Combine([string]$i.ExtendedProperty('System.Recycle.DeletedFrom'),[string]$i.Name)
    if ($f -eq $path -or $f -eq [IO.Path]::Combine([IO.Path]::GetDirectoryName($path),[IO.Path]::GetFileNameWithoutExtension($path))) { if (-not $hit -or $i.ModifyDate -ge $hit.ModifyDate) { $hit=$i } } }
  if (-not $hit) { throw 'it is not in the Recycle Bin' }
  $hit.InvokeVerb('undelete'); for($n=0;$n -lt 30 -and -not (Test-Path -LiteralPath $path);$n++){ Start-Sleep -Milliseconds 100 }
  return (Test-Path -LiteralPath $path)
}
function Olds($a) { $n=@(); foreach($x in $a.Cells){ $n+=@{a=$x.Address($false,$false);f=[string]$x.Formula} }; return ,$n }
function Rgb($h) { $h=$h.TrimStart('#'); return [Convert]::ToInt32($h.Substring(0,2),16)+256*[Convert]::ToInt32($h.Substring(2,2),16)+65536*[Convert]::ToInt32($h.Substring(4,2),16) }
function Work($q) {
  $out=@{ok=$true}
  if ($q.do -eq 'ping') { return $out }
  if ($q.do -eq 'folders') {
    # which folder every File Explorer window shows, and which files are selected there and on the desktop
    $sh=New-Object -ComObject Shell.Application; $n=@()
    foreach($x in $sh.Windows()){ try { $sel=@(); foreach($i in $x.Document.SelectedItems()){ $sel+=[string]$i.Path }; $n+=@{h=[long]$x.HWND;path=[string]$x.Document.Folder.Self.Path;name=[string]$x.LocationName;sel=$sel} } catch {} }
    try { $hw=0; $d=$sh.Windows().FindWindowSW(0,$null,8,[ref]$hw,1); $sel=@(); foreach($i in $d.Document.SelectedItems()){ $sel+=[string]$i.Path }; $n+=@{h=0;path='desktop';name='desktop';sel=$sel} } catch {}
    $out.open=$n; return $out
  }
  if ($q.do -eq 'unbin') { $out.ok=[bool](Unbin $q.path); return $out }
  if ($q.do -eq 'brightness') {
    $n=(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness
    $t= if ($q.p -ne $null) { [int]$q.p } else { [int]$n+[int]$q.by }; $t=[Math]::Max(5,[Math]::Min(100,$t))
    Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods | Invoke-CimMethod -MethodName WmiSetBrightness -Arguments @{Timeout=[uint32]1;Brightness=[byte]$t} | Out-Null
    Start-Sleep -Milliseconds 250
    $out.now=[int](Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness | Select-Object -First 1).CurrentBrightness; return $out
  }
  $app=Get-App $q
  if ($q.do -eq 'save') {
    $doc= if ($q.app -eq 'Excel') {$app.ActiveWorkbook} elseif ($q.app -eq 'Word') {$app.ActiveDocument} else {$app.ActivePresentation}
    if ($q.app -eq 'Word') { $path=[string]$q.path; $kind=[int]$q.format; $doc.SaveAs2([ref]$path,[ref]$kind) } else { $doc.SaveAs([string]$q.path,[int]$q.format) }
    $out.path=$doc.FullName; return $out
  }
  if ($q.do -eq 'new') { $out.book= if ($q.app -eq 'Word') { $app.Documents.Add().Name } else { $app.Workbooks.Add().Name }; return $out }
  if ($q.do -eq 'discard') { $app.DisplayAlerts=$false; try { for($i=$app.Workbooks.Count;$i -ge 1;$i--){ $b=$app.Workbooks.Item($i); if (-not $b.Path -or @($q.names) -contains $b.Name) { $b.Close($false) } } } finally { $app.DisplayAlerts=$true }; return $out }
  if ($q.do -eq 'text') { $app.Selection.TypeText([string]$q.text); $out.now=$app.ActiveDocument.Characters.Count; return $out }
  $ws=$app.ActiveSheet
  if (-not $ws) { throw 'no sheet is open' }
  if ($q.do -eq 'read') {
    $u=$ws.UsedRange; $out.used=$u.Address($false,$false); $out.cell=$app.ActiveCell.Address($false,$false); $out.sheet=$ws.Name; $out.book=$app.ActiveWorkbook.Name
    $rows=@(); $r=[Math]::Min($u.Rows.Count,25); $c=[Math]::Min($u.Columns.Count,8)
    for($i=1;$i -le $r;$i++){ $row=@(); for($j=1;$j -le $c;$j++){ $row+=[string]$u.Cells.Item($i,$j).Formula }; $rows+=($row -join ' | ') }
    $out.rows=$rows; return $out
  }
  if ($q.do -eq 'restore') { foreach($x in @($q.old)){ $ws.Range([string]$x.a).Formula=[string]$x.f }; return $out }
  if ($q.do -eq 'sheet') { $s=$app.ActiveWorkbook.Worksheets.Add([Type]::Missing,$ws); if ($q.name) { $s.Name=[string]$q.name }; $out.at=$s.Name; return $out }
  $at= if ($q.at -eq 'used') { $ws.UsedRange.Address($false,$false) } elseif ($q.at -eq 'cell') { $app.ActiveCell.Address($false,$false) } elseif ($q.at -eq 'selection') { $app.Selection.Address($false,$false) } elseif ($q.at -match '^([A-Za-z]{1,3})\+$') { $r=$ws.UsedRange.Row+$ws.UsedRange.Rows.Count; while($r -gt 1 -and -not $ws.Range($Matches[1]+($r-1)).Formula){ $r-- }; $Matches[1]+$r } elseif ($q.at -match '^(\d{1,5})\+$') { $r=[int]$Matches[1]; $c=$ws.UsedRange.Column+$ws.UsedRange.Columns.Count; while($c -gt 1 -and -not $ws.Cells.Item($r,$c-1).Formula){ $c-- }; $ws.Cells.Item($r,$c).Address($false,$false) } elseif ($q.at -eq 'next') { $l=$ws.UsedRange; if ($l.Count -eq 1 -and -not $l.Formula) { 'A1' } else { 'A'+($l.Row+$l.Rows.Count) } } else { [string]$q.at }
  $a=$ws.Range([string]$at)
  if ($q.do -eq 'write' -or $q.do -eq 'table') {
    $h=@($q.rows).Count; $w=(@($q.rows) | ForEach-Object { @($_.c).Count } | Measure-Object -Maximum).Maximum; $a=$a.Cells.Item(1,1).Resize($h,$w)
  }
  if ($a.CountLarge -gt 4000 -and $q.do -ne 'select' -and $q.do -ne 'format' -and $q.do -ne 'calc' -and $q.do -ne 'sum' -and $q.do -ne 'delete' -and $q.do -ne 'insert') { throw 'too many cells at once' }
  if ($q.do -eq 'move') {
    $b=$ws.Range([string]$q.to).Cells.Item(1,1).Resize($a.Rows.Count,$a.Columns.Count)
    $out.old=(Olds $a)+(Olds $b); $a.Cut($b) | Out-Null; $b.Select() | Out-Null; $out.at=$b.Address($false,$false); $out.now=Texts $b; return $out
  }
  if ($q.do -eq 'delete' -or $q.do -eq 'insert') {
    $part= if ($q.what -eq 'columns') { $a.EntireColumn } else { $a.EntireRow }; $out.at=$part.Address($false,$false)
    if ($q.do -eq 'insert') { $part.Insert() | Out-Null; return $out }
    $both=$app.Intersect($part,$ws.UsedRange); if ($both -and $both.CountLarge -gt 4000) { throw 'too many cells at once' }
    if ($both) { $out.old=Olds $both } else { $out.old=@() }
    $part.Delete() | Out-Null; return $out
  }
  if ($q.do -eq 'sum') {
    $fn= if ($q.fn) { [string]$q.fn } else { 'SUM' }
    # a total under the numbers of every column in the range (or one column)
    $last=$ws.UsedRange.Row+$ws.UsedRange.Rows.Count-1; $done=@()
    foreach($col in $a.Columns){ $c=$col.Column; $r=$last; while($r -gt 1 -and (-not $ws.Cells.Item($r,$c).Formula -or [string]$ws.Cells.Item($r,$c).Formula -match '^=(SUM|AVERAGE|MAX|MIN|COUNT)\(')){ $r-- }   # an older total isn't one of the numbers
      $top=$r; while($top -gt 1 -and ($ws.Cells.Item($top-1,$c).Value2 -is [double])){ $top-- }
      if ($ws.Cells.Item($r,$c).Value2 -is [double]) { $n=$r+1; while($ws.Cells.Item($n,$c).Formula){ $n++ }; $t=$ws.Cells.Item($n,$c); $out.old+=@(@{a=$t.Address($false,$false);f=''}); $t.Formula='='+$fn+'('+$ws.Range($ws.Cells.Item($top,$c),$ws.Cells.Item($r,$c)).Address($false,$false)+')'; $done+=($t.Address($false,$false)+' = '+$t.Text) } }
    if (-not $done) { throw 'no numbers there to add up' }
    $out.at=($done -join ', '); return $out
  }
  if ($q.do -eq 'chart') {
    $kinds=@{column=51;bar=57;line=4;pie=5;scatter=-4169;area=1}; $k=$kinds[[string]$q.kind]; if (-not $k) { $k=51 }
    $s=$ws.Shapes.AddChart2(-1,$k,$a.Left+$a.Width+20,$a.Top+5,420,260); $s.Chart.SetSourceData($a); if ($q.name) { $s.Chart.HasTitle=$true; $s.Chart.ChartTitle.Text=[string]$q.name }; $out.at=$at; return $out
  }
  $a.Select() | Out-Null; $out.at=$a.Address($false,$false)
  if ($q.do -eq 'select') { return $out }
  if ($q.do -eq 'calc') { $v=$app.Evaluate('='+$q.fn+'('+$out.at+')'); if ($v -isnot [double]) { throw 'no numbers there' }; $out.now=[string][Math]::Round($v,4); return $out }
  if ($q.do -eq 'sort') {
    $out.old=Olds $a; $key=$ws.Range([string]$q.by+$a.Row); $order= if ($q.desc) {2} else {1}
    $a.Sort($key,$order,[Type]::Missing,[Type]::Missing,1,[Type]::Missing,1,[int]$q.header) | Out-Null; $out.now=Texts $a; return $out
  }
  if ($q.do -eq 'clear') { $out.old=Olds $a; $a.ClearContents() | Out-Null; $out.now=Texts $a; return $out }
  if ($q.do -eq 'write' -or $q.do -eq 'table') {
    $out.old=Olds $a; $i=0
    foreach($row in @($q.rows)){ $i++; $j=0; foreach($v in @($row.c)){ $j++; if ($v -ne $null) { if ($v -is [string]) { $a.Cells.Item($i,$j).Formula=[string]$v } else { $a.Cells.Item($i,$j).Formula=[double]$v } } } }
  }
  if ($q.do -eq 'table') {
    $head=$a.Rows.Item(1); $head.Font.Bold=$true; $head.Interior.Color=(Rgb '#1f4e79'); $head.Font.Color=(Rgb '#ffffff'); $a.Borders.LineStyle=1; $a.Borders.Color=(Rgb '#bfbfbf'); $a.Columns.AutoFit() | Out-Null
    $n=$a.Rows.Count; if ($n -gt 1 -and ([string]$a.Cells.Item($n,1).Text) -match '^total') { $a.Rows.Item($n).Font.Bold=$true }
  }
  if ($q.do -eq 'format') {
    if ($q.bold -ne $null) { $a.Font.Bold=[bool]$q.bold }; if ($q.italic -ne $null) { $a.Font.Italic=[bool]$q.italic }
    if ($q.color) { $a.Font.Color=(Rgb $q.color) }; if ($q.fill) { $a.Interior.Color=(Rgb $q.fill) }; if ($q.size) { $a.Font.Size=[double]$q.size }
    if ($q.number) { $f=@{money='$#,##0.00';percent='0%';number='#,##0.00';whole='#,##0';date='yyyy-mm-dd'}[[string]$q.number]; if ($f) { $a.NumberFormat=$f } }
    if ($q.borders) { $a.Borders.LineStyle=1 }; if ($q.center) { $a.HorizontalAlignment=-4108 }; $a.Columns.AutoFit() | Out-Null
  }
  $out.now=Texts $a; return $out
}
function Answer($line) {
  try { $r=Work ($line | ConvertFrom-Json) } catch { $r=@{ok=$false;why=$_.Exception.Message;line=([string]$_.InvocationInfo.Line).Trim()} }
  [Console]::Out.WriteLine('>>'+($r | ConvertTo-Json -Depth 5 -Compress)); [Console]::Out.Flush()
}
if ($env:FEATHERFALL_ASK) { Answer ([IO.File]::ReadAllText($env:FEATHERFALL_ASK)); exit }
$in=New-Object IO.StreamReader([Console]::OpenStandardInput())
while (($line=$in.ReadLine()) -ne $null) { if ($line.Trim()) { Answer $line; $Error.Clear(); [GC]::Collect(); [GC]::WaitForPendingFinalizers(); [GC]::Collect() } }
"""


class Helper:
    """The PowerShell helper: started once, kept warm, restarted if it ever hangs."""

    def __init__(self, script=OFFICE):
        self.script = script
        self.p, self.lock, self.lines, self.once = None, threading.Lock(), None, False

    def _start(self):
        self.p = subprocess.Popen(["powershell", "-NoProfile", "-NonInteractive", "-InputFormat", "None", "-Command", self.script], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, text=True, encoding="utf-8", errors="replace", bufsize=1, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        self.lines = queue.Queue()

        def read(pipe, q):
            for line in pipe:
                if line.startswith(">>"):
                    q.put(line[2:])
            q.put("")
        threading.Thread(target=read, args=(self.p.stdout, self.lines), daemon=True).start()

    def _once(self, data, timeout):
        """If the open helper won't talk on this PC: start a new one for each question. Slower (about a second), same script."""
        fd, name = tempfile.mkstemp(suffix=".json")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(json.dumps(data))
            r = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-InputFormat", "None", "-Command", self.script], capture_output=True, text=True, encoding="utf-8", errors="replace",
                               stdin=subprocess.DEVNULL, timeout=timeout + 8, env={**os.environ, "FEATHERFALL_ASK": name}, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            got = next((x[2:] for x in r.stdout.splitlines() if x.startswith(">>")), "")
            return json.loads(got) if got else {"ok": False, "why": "no answer from Windows"}
        except subprocess.TimeoutExpired:
            return {"ok": False, "why": "the app is busy (a box may be open, or a cell is being edited)"}
        finally:
            os.unlink(name)

    def warm(self):
        """Started before you need it, so the first cell is as fast as the tenth."""
        if WIN and not self.once and self.p is None:
            t = time.perf_counter()
            self.once = not self.ask({"do": "ping"}, 12).get("ok")
            print(f"  Excel helper: {'one question at a time' if self.once else f'ready in {time.perf_counter() - t:.1f} s'}")

    def ask(self, data, timeout=15):
        if self.once:
            return self._once(data, timeout)
        with self.lock:
            for fresh in (False, True):
                if self.p is None or self.p.poll() is not None:
                    self._start()
                try:
                    self.p.stdin.write(json.dumps(data) + "\n")
                    self.p.stdin.flush()
                    got = self.lines.get(timeout=timeout)
                    if got:
                        return json.loads(got)
                except (OSError, ValueError):
                    pass
                except queue.Empty:
                    self.stop()
                    return {"ok": False, "why": "the app is busy (a box may be open, or a cell is being edited)"}
                self.stop()
            return {"ok": False, "why": "no answer"}

    def stop(self):
        if self.p:
            try:
                self.p.kill()
            except OSError:
                pass
        self.p = None


HELPER = Helper()
atexit.register(HELPER.stop)
HELPER2 = Helper(helper2.SCRIPT)          # Word, PowerPoint, facts, pictures: started the first time it's needed
atexit.register(HELPER2.stop)


def _inner_window(app):
    """The part of the program's window that shows the document: it can hand over the object model."""
    if not WIN:
        return 0
    from ctypes import wintypes
    want, found, u = {"Excel": ("EXCEL7",), "Word": ("_WwG",), "PowerPoint": ("paneClassDC", "mdiClass")}[app], [], ctypes.windll.user32
    proto = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)

    def cb(h, _):
        buf = ctypes.create_unicode_buffer(64)
        u.GetClassNameW(wintypes.HWND(h), buf, 64)
        if buf.value in want:
            found.append(h)
        return not found
    keep = proto(cb)
    top = [h for h, t in winctl.list_windows() if re.search(rf"\b{app}\s*$", t, re.I)]
    for h in top:
        u.EnumChildWindows(wintypes.HWND(h), keep, 0)
        if found:
            return int(found[0])
    return 0


def office(app, do, **k):
    try:
        k.setdefault("hwnd", _inner_window(app))
    except Exception:
        k["hwnd"] = 0
    try:
        return HELPER.ask({"app": app, "do": do, **k})
    except Exception as e:
        return {"ok": False, "why": f"{type(e).__name__}: {str(e)[:80]}"}


CELL = re.compile(r"[A-Za-z]{1,3}[1-9]\d{0,6}(?::[A-Za-z]{1,3}[1-9]\d{0,6})?")


NET = re.compile(r"\b(?:WEBSERVICE|HYPERLINK|IMPORTDATA|CALL|REGISTER|EXEC)\s*\(|\|\s*'", re.I)
DOES = {"write": "wrote", "table": "made a table at", "clear": "cleared", "select": "selected", "move": "moved to", "sort": "sorted", "format": "formatted", "sum": "added up:", "chart": "made a chart of", "sheet": "new sheet", "calc": "worked out", "delete": "deleted", "insert": "added an empty one at"}


def _list(x):
    x = x.get("value", []) if isinstance(x, dict) and "Count" in x else x        # an old PowerShell quirk
    return x if isinstance(x, list) else [] if x is None else [x]


def excel(do, at="A1", rows=None, to=None, **more):
    """Everything in the open sheet: write, table, clear, select, move, sort, format, sum, chart, sheet, delete, insert, new.
    Returns (ok, what's in the cells now)."""
    if do == "new":
        got = office("Excel", "new")
        if got.get("ok"):
            return True, f"new sheet {got.get('book')}"
        import fastpath
        w = fastpath.match_window("excel", app_only=True)
        for _ in range(2):                                # Excel does nothing while a box waits, or while a cell is being typed in
            box = winctl.blocking(w[0]) if w else None
            if box:
                gone = winctl.dismiss(box)
                print(f"    (Excel was waiting for an answer to a box: {'closed it with Esc' if gone else 'it does not go away'})")
                if not gone:
                    return False, "Excel is waiting for an answer to a message on the screen first"
            elif w and re.search(r"reject|busy|80010001|800AC472", str(got.get("why", "")), re.I) and winctl.focus_window(w[0]):
                winctl.press(["enter"])                   # finishes the cell, nothing you typed is lost
                time.sleep(.2)
            else:
                break
            got = office("Excel", "new")
            if got.get("ok"):
                return True, f"new sheet {got.get('book')}"
        if winctl.save_boxes():
            return False, "Excel is waiting for an answer to a message on the screen first"
        before = winctl.foreground_title()
        winctl.press(["ctrl", "n"])                       # works on Excel's first page too
        now = winctl.wait_for_foreground_change(before, 4.0)
        return bool(now), f"new sheet {now}" if now else "Excel didn't open a new sheet"
    if do not in DOES:
        return False, f"unknown Excel action {do}"
    at = str(at or ("used" if do in ("sort", "chart", "format", "sum") else "A1")).replace("$", "").strip()
    if re.fullmatch(r"[A-Za-z]{1,3}", at) and at.lower() not in ("used", "cell"):
        at = f"{at}:{at}" if do in ("sum", "calc", "format", "select", "delete", "insert", "clear", "sort", "chart") else f"{at}1"
    if re.fullmatch(r"\d{1,7}", at):
        at = f"{at}:{at}"
    if at not in ("used", "cell", "selection", "next") and not re.fullmatch(r"[A-Za-z]{1,3}\+|\d{1,5}\+", at) and not CELL.fullmatch(at) and not re.fullmatch(r"[A-Za-z]{1,3}:[A-Za-z]{1,3}|\d{1,7}:\d{1,7}", at):
        return False, f"'{at}' isn't a cell"
    k = {"at": at}
    if do in ("write", "table"):
        rows = rows if isinstance(rows, list) and rows else [[rows]]
        rows = [r if isinstance(r, list) else [r] for r in rows][:400]
        width = max(len(r) for r in rows)
        k["rows"] = [{"c": [None if v is None else v if isinstance(v, (int, float)) and not isinstance(v, bool) else str(v) for v in r] + [None] * (width - len(r))} for r in rows]
        if NET.search(json.dumps(k["rows"])):
            return False, "that formula could reach the internet, so I won't write it"
    if do == "move":
        to = str(to or "A1").replace("$", "").strip()
        k["to"] = to + "1" if re.fullmatch(r"[A-Za-z]{1,3}", to) else to
        if not CELL.fullmatch(k["to"]):
            return False, f"'{to}' isn't a cell"
    if do == "sort":
        by = str(more.get("by") or "A").upper()
        if not re.fullmatch(r"[A-Z]{1,3}", by):
            return False, "sort by which column?"
        k.update(by=by, desc=bool(more.get("desc")), header=1 if more.get("header") else 0)
    if do == "format":
        for n in ("bold", "italic", "borders", "center", "size"):
            if more.get(n) is not None:
                k[n] = more[n]
        for n in ("color", "fill"):
            if re.fullmatch(r"#[0-9A-Fa-f]{6}", str(more.get(n) or "")):
                k[n] = more[n]
        if more.get("number") in ("money", "percent", "number", "whole", "date"):
            k["number"] = more["number"]
    if do in ("sum", "calc"):
        k["fn"] = str(more.get("fn") or "SUM").upper() if str(more.get("fn") or "SUM").upper() in ("SUM", "AVERAGE", "MAX", "MIN", "COUNT") else "SUM"
    if do in ("delete", "insert"):
        k["what"] = "columns" if re.match(r"[A-Za-z]+(?::|$)", at) else "rows"
    if do in ("clear", "sort", "chart") and re.fullmatch(r"[A-Za-z]{1,3}:[A-Za-z]{1,3}|\d+:\d+", at):        # a whole column: only the part that's used
        a, b = at.split(":")
        n = _used_rows()
        k["at"] = f"{a}1:{b}{n}" if a.isalpha() else f"A{a}:Z{b}"
    if do in ("chart", "sheet"):
        k.update(kind=str(more.get("kind") or "column"), name=re.sub(r"[\\/?*\[\]:]", "", str(more.get("name") or ""))[:31] or None)
    got = office("Excel", do, **k)
    if not got.get("ok") and "no sheet" in got.get("why", "") and do in ("write", "table") and office("Excel", "new").get("ok"):
        got = office("Excel", do, **k)                    # Excel was still on its first page
    if not got.get("ok"):
        print(f"    (Excel: {got.get('why')} at: {str(got.get('line') or '')[:170]})")
        return False, f"Excel didn't take it ({got.get('why', '')[:90]})"
    if got.get("old") is not None:
        old, where = _list(got["old"]), got.get("at")

        def back():
            if do == "delete":
                office("Excel", "insert", at=where, what=k["what"])
            office("Excel", "restore", old=old)
        _undoable(f"{do} {where}", back)
    elif do == "insert":
        _undoable("the empty one", lambda: office("Excel", "delete", at=got.get("at"), what=k["what"]))
    now = _list(got.get("now"))
    if do == "calc":
        return bool(now), f"the {k['fn'].lower()} is {now[0]}" if now else "no numbers there"
    does = {"AVERAGE": "the average:", "MAX": "the highest:", "MIN": "the lowest:", "COUNT": "how many:"}.get(k.get("fn"), DOES[do]) if do == "sum" else DOES[do]
    return True, f"{does} {got.get('at')}" + (f", it now shows: {', '.join(map(str, now))[:260]}" if do in ("write", "table", "move", "sort") else "")


def _used_rows():
    m = re.search(r"(\d+)$", str(office("Excel", "read").get("used") or "A1"))
    return int(m[1]) if m else 1


def headers():
    """{'price': 'C'}: the words in the first row, so "sort by price" means the right column."""
    g = office("Excel", "read")
    rows = _list(g.get("rows"))
    m = re.match(r"([A-Z]+)(\d+)", str(g.get("used") or ""))
    if not rows or not m or len(m[1]) > 1:
        return {}
    return {c.strip().lower(): chr(ord(m[1]) + i) for i, c in enumerate(str(rows[0]).split(" | ")) if c.strip() and not re.fullmatch(r"[\d.,$%-]+", c.strip())}


def sheet_text():
    """What's in the open sheet, for the AI's plan."""
    g = office("Excel", "read")
    if not g.get("ok"):
        return ""
    rows = _list(g.get("rows"))
    body = "\n".join(str(r)[:160] for r in rows) if any(str(r).strip(" |") for r in rows) else "(empty)"
    return f"OPEN SHEET: {g.get('book')} / {g.get('sheet')}, active cell {g.get('cell')}, used {g.get('used')}:\n{body}"


FORMAT = {"Excel": (".xlsx", 51), "Word": (".docx", 16), "PowerPoint": (".pptx", 24)}


def discard_all(app):
    """Closes every open workbook or document without saving. Only called after a spoken yes."""
    name = {"excel": "Excel.Application", "word": "Word.Application"}[app]
    script = (f"$n=0; try {{ $a=[Runtime.InteropServices.Marshal]::GetActiveObject('{name}') }} catch {{ '0'; exit }}; " +
              ("foreach($b in @($a.Workbooks)) { $b.Close($false); $n++ }; " if app == "excel" else "foreach($b in @($a.Documents)) { $b.Close([ref]0); $n++ }; ") + "$a.Quit(); $n")
    try:
        out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], capture_output=True, text=True, timeout=20, creationflags=0x08000000).stdout.strip()
        n = int(out.splitlines()[-1]) if out else 0
        return True, f"closed {n} {'workbook' if app == 'excel' else 'document'}{'s' if n != 1 else ''} without saving"
    except (OSError, ValueError, subprocess.TimeoutExpired) as e:
        return False, f"{app.capitalize()} didn't answer: {str(e)[:60]}"


def save_office(app, name, folder):
    ext, fmt = FORMAT[app]
    p = _free(folder / (name + ext))
    got = office(app, "save", path=str(p), format=fmt)
    return p if got.get("ok") and p.exists() else None


# ---------- the PC itself ----------
def volume(percent):
    """Each tap of the volume key is 2%: down to silent, then up. Exact on every PC."""
    percent = max(0, min(100, int(percent)))
    winctl.press(["media_volume_down"] * 50)
    if percent:
        winctl.press(["media_volume_up"] * round(percent / 2))
    return True, f"volume is {round(percent / 2) * 2}%"


def brightness(percent=None, by=0):
    got = HELPER.ask({"do": "brightness", "p": percent, "by": by})
    return (True, f"brightness is {got['now']}%") if got.get("ok") and got.get("now") is not None else (False, "this screen's brightness can't be set from here")


def dark_mode(on=True):
    import winreg
    path = r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path, 0, winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE) as k:
        for n in ("AppsUseLightTheme", "SystemUsesLightTheme"):
            winreg.SetValueEx(k, n, 0, winreg.REG_DWORD, 0 if on else 1)
        ok = winreg.QueryValueEx(k, "AppsUseLightTheme")[0] == (0 if on else 1)
    done = ctypes.c_ulong()
    ctypes.windll.user32.SendMessageTimeoutW(0xFFFF, 0x001A, 0, ctypes.c_wchar_p("ImmersiveColorSet"), 2, 200, ctypes.byref(done))
    _undoable("dark mode", lambda: dark_mode(not on))
    return ok, f"dark mode is {'on' if on else 'off'}"


def battery():
    if not WIN:
        return False, "no battery information"

    class S(ctypes.Structure):
        _fields_ = [("ac", ctypes.c_ubyte), ("flag", ctypes.c_ubyte), ("pct", ctypes.c_ubyte), ("saver", ctypes.c_ubyte), ("left", ctypes.c_ulong), ("full", ctypes.c_ulong)]
    s = S()
    ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(s))
    if s.pct > 100:
        return False, "this PC has no battery"
    more = ", charging" if s.ac == 1 else f", about {s.left // 3600} h {s.left % 3600 // 60} min left" if s.left < 360000 else ""
    return True, f"battery is at {s.pct}%{more}"


def storage():
    u = shutil.disk_usage(Path.home())
    return True, f"{u.free // 10**9} GB free of {u.total // 10**9} GB"


def pc(do, value=None):
    """One door for the AI's plans: volume, brightness, dark_mode, battery, storage."""
    try:
        if do == "volume":
            return volume(value)
        if do == "brightness":
            return brightness(value)
        if do == "dark_mode":
            return dark_mode(str(value).lower() not in ("off", "false", "0", "none", "light"))
        if do in ("battery", "storage"):
            return {"battery": battery, "storage": storage}[do]()
    except Exception as e:
        return False, f"{do} failed: {str(e)[:80]}"
    return False, f"unknown: {do}"
