"""How Windows and its apps work, for the AI that plans tasks. It gets only the pages a task needs (a few lines),
so it knows the exact keys, names and places instead of guessing, and the request stays small, quick and free.

Settings addresses are from Microsoft's own list: learn.microsoft.com/windows/apps/develop/launch/launch-settings
Add your own page: (words that call for it, words in the window title that call for it, the advice).
"""
import re

SETTINGS = {
    "display": r"displays?|resolution|brightness|screen size|scaling|orientation|second (?:screen|monitor)", "nightlight": r"night ?light|blue light",
    "sound": r"sounds?|speakers?|microphone volume|output device", "bluetooth": r"bluetooth|pair", "network-wifi": r"wi-?fi|wireless|internet connection",
    "network-airplanemode": r"air ?plane mode|flight mode", "network-vpn": r"vpn", "network-mobilehotspot": r"hot ?spot", "easeofaccess-display": r"text size|bigger text|larger text|font size",
    "easeofaccess-mousepointer": r"mouse pointer|cursor size|pointer size|bigger (?:cursor|pointer)", "devices-touchpad": r"touch ?pad|gestures", "mousetouchpad": r"mouse speed|mouse settings|scroll speed",
    "personalization-background": r"wallpaper|background", "personalization-colors": r"dark mode|light mode|dark theme|accent colou?r|transparency", "themes": r"themes?",
    "lockscreen": r"lock ?screen", "taskbar": r"task ?bar", "windowsupdate": r"windows updates?|update windows|check for updates", "appsfeatures": r"uninstall|installed apps|remove an? app",
    "defaultapps": r"default (?:apps?|browser)", "startupapps": r"start ?up apps?|apps that start", "powersleep": r"sleep|power settings|turn off (?:the )?screen after", "batterysaver": r"battery saver|battery",
    "storagesense": r"storage|disk space|free up space", "notifications": r"notifications?", "quiethours": r"do not disturb|focus assist", "dateandtime": r"date and time|time ?zone|clock settings",
    "regionlanguage": r"languages?|keyboard layout|region", "typing": r"auto ?correct|typing settings", "privacy-microphone": r"microphone (?:access|permission|privacy)", "privacy-webcam": r"camera (?:access|permission|privacy)",
    "multitasking": r"multi ?tasking|snap(?:ping)? windows", "about": r"about (?:my|this) (?:pc|computer|laptop)|pc name|how much ram|specs", "printers": r"printers?", "clipboard": r"clipboard (?:history|settings)",
    "easeofaccess-magnifier": r"magnifier", "easeofaccess-closedcaptioning": r"captions?|subtitles settings", "signinoptions": r"sign-?in options|windows hello|fingerprint", "easeofaccess-colorfilter": r"colou?r filters?|colou?r ?blind",
}
_SET = [(k, re.compile(rf"\b(?:{v})\b", re.I)) for k, v in SETTINGS.items()]

PAGES = [  # (asked for, window in front, what to know)
    (r"\b(?:text|words|letters|font|writing)\b.*\b(?:bigger|larger|smaller|size|big)\b|\b(?:bigger|larger) (?:text|font|words|letters)", "", 'Bigger text in all of Windows, exactly these lines: {"op":"open","app":"ms-settings:easeofaccess-display"} then {"op":"set","name":"Text size","kind":"slider","value":125} (100 to 225) then {"op":"click","name":"Apply"}. '
     'On ONE web page or document: key "zoom in" instead.'),
    (r"night ?light", "", 'Night light: open ms-settings:nightlight, then the button "Turn on now" (it becomes "Turn off now": use that as expect).'),
    (r"dark mode|light mode|dark theme", "", 'Dark mode: ms-settings:personalization-colors, dropdown "Choose your mode", then "Dark" or "Light".'),
    (r"\b(?:turn|switch|enable|disable|set|change|make)\b.*\b(?:on|off|mode|setting|bluetooth|wifi|brightness|wallpaper|background)", r"^settings", "Settings pages: a switch is a button or checkbox with the setting's name. Opening the page is only step one: click the switch, then check that it changed."),
    (r"\b(?:files?|folders?|desktop|documents?|downloads?|recycle|rename|zip|move|copy|delete)\b", r"file explorer|^(?:desktop|documents|downloads|pictures|recycle bin)",
     'Files: open, move, copy, rename and delete ONLY with {"op":"file"}, one line per file or folder, using the exact names listed below. Never click icons for that. '
     'Only to show something: icons on the desktop and in File Explorer are listitems, one click selects, double_click opens. To reach a folder: open file explorer, key "address bar", type its name (Desktop, Documents, Downloads, Pictures), enter. Key "new folder" makes one. Desktop hidden behind windows: key "show desktop".'),
    (r"\b(?:excel|spreadsheets?|cells?|columns?|rows?|workbook|numbers|sum|chart|table)\b", r"excel",
     'Excel: no sheet open yet, or a new one wanted: {"op":"excel","do":"new"} first. Move cells with do "move". Fill, change or empty cells ONLY with {"op":"excel"}: one list per row, so a column of three is [[1],[2],[3]]. Never type into cells. A list or table with headings = one "table" line at A1 with every row in it; then "chart", "sort" or "format" if asked. '
     'Replacing what is there = clear the used range, then write. Formulas start with =, for example =SUM(A1:A10). Keys: "autosum", "bold", "fill down", "next sheet", "find and replace". Only add totals when asked. "One to ten with an increment of 0.5" = start at 1, add 0.5 each time, stop at 10: 1, 1.5, 2 … 9.5, 10 (19 numbers).'),
    (r"\bword\b|\b(?:document|essay|letter|report)\b", r"\bword$", 'Word: start = "Blank document" on its first page, then just type at the cursor. Heading = key "heading 1" before typing the line, key "normal text" after it. Replace everything = key "select all", then type. Keys: "bold", "center", "find and replace".'),
    (r"\b(?:power ?point|slides?|presentation)\b", r"powerpoint", 'PowerPoint: "Blank Presentation" first. Click "Click to add title", type. Key "new slide" adds a slide. Key f5 starts the show, escape ends it.'),
    (r"\bnotepad\b", r"notepad$", 'Notepad: one big document box: type at the cursor. Replace everything = key "select all", then type. It keeps old tabs open: for a new note use key "new tab" first, unless the user means the open one. A * in the title = not saved.'),
    (r"\bone ?note\b", r"onenote", 'OneNote: click on the page before typing. Key "new page" makes a page; the first line is its title. Handwriting is ink, not text: Draw tab, then "Eraser" or "Lasso Select", then drag.'),
    (r"\b(?:chrome|browser|website|google|tab|web|page|bookmark|incognito)\b", r"chrome$|edge$|firefox$",
     'Browser: go anywhere with {"op":"open","app":"full web address"} (opens a new tab) or key "address bar", type, enter (same tab). Keys: "new tab", "close tab", "reopen tab", "next tab", "find" (search in the page), "refresh", "go back". Menus on a page may load late: use names, not ids, for what comes after a click.'),
    (r"\byou ?tube\b|\bvideos?\b|\bsong\b", r"youtube", 'YouTube: search with https://www.youtube.com/results?search_query=words. Open a numbered video only with {"op":"video","n":5}. On a video: key "k"-style shortcuts don\'t work here; use the buttons "Play", "Pause", "Mute", "Full screen", "Skip".'),
    (r"\b(?:save|saving)\b", r"^save as", 'Saving: {"op":"save_as"} does the whole Save As box. A file is saved only when the box is gone and the title has no * or shows the name.'),
    (r"\b(?:message|text|write to|tell|send)\b", "", 'Messages to people: 1. {"op":"person","who":"…"} opens the right chat (it asks when two people fit)  2. type into the message box, or {"op":"attach"} for a file  3. key enter ONLY if the user said send. The last check before sending is automatic.'),
    (r"\b(?:install|download)\b", "", 'Installing: prefer the Microsoft Store (open "microsoft store", search, "Get" or "Install"). Never run a downloaded file unless the user asked for exactly that.'),
    (r"\b(?:clipboard|copied)\b", "", 'Clipboard history: key "clipboard history", then pick an item.'),
    (r"\b(?:frozen|not responding|stuck|slow|task manager)\b", "", 'Frozen app: key "task manager", select it in the list, "End task". Unsaved work in it is lost, so do that only if asked.'),
    (r"\b(?:screen ?shot|snip)\b", "", 'Screenshot of part of the screen: key "screenshot", then drag. Whole screen: it lands in Pictures, Screenshots.'),
]
import win_map  # noqa: E402

PAGES += win_map.APPS
_PAGES = [(re.compile(a, re.I), re.compile(b, re.I) if b else None, t) for a, b, t in PAGES]

BASICS = ("Windows basics: only the window in front gets your keys, so open or focus the right one first. A dialog (Save As, Open, a question) blocks its app until you answer it. "
          "Dropdowns and menus must be opened before their items exist. An app's file menu is \"File\" or \"File Tab\". Closing with unsaved work asks \"Save\" or \"Don't save\": never pick Don't save unless told.")


def settings_page(text: str) -> str:
    """'open the bluetooth settings' -> 'ms-settings:bluetooth', or ''."""
    hits = [(m.end() - m.start(), k) for k, r in _SET for m in [r.search(text)] if m]
    return "ms-settings:" + max(hits)[1] if hits else ""


def pages(goal: str, window: str = "", most=3) -> str:
    """The advice this task needs: about 100-400 words, never the whole guide."""
    goal = goal.split("\n(You already tried")[0]
    front = re.split(r"\s[-–—]\s", window or "")[-1].strip()
    scored = []
    for i, (a, b, t) in enumerate(_PAGES):
        s = 2 * bool(a.search(goal)) + (bool(b and (b.search(front) or b.search(window or ""))) and 1.5)
        if s:
            scored.append((-s, i, t))
    out = [BASICS] + [t for *_, t in sorted(scored)[:most]]
    if re.search(r"\b(?:setting|turn|change|enable|disable|switch|open|go to|bigger|smaller|set|make)\b", goal, re.I) and (page := settings_page(goal)):
        out.append(f"The settings page for this: {page}")
    return "\n".join("- " + t for t in out)
