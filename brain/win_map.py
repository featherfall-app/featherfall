"""The map of Windows 11: every key that does something, every settings page, special folder and system tool, and how the usual apps are used.
It feeds the catalog (catalog.py), so an AI finds "the thing that shows my copied stuff" by meaning and gets the exact key, page or place.

Keys: Microsoft's own list (support.microsoft.com, "Keyboard shortcuts in Windows"), December 2026.
Settings pages: Microsoft's own list (learn.microsoft.com, "Launch Windows Settings"), December 2026.
Left out on purpose: keys and tools that lock you out, delete for good or run commands (Win+R, Win+X, Shift+Delete, registry editor, terminals …).
"""
import os
import re

from tools import tool

# name | keys | what it does | other words people use
KEYS = """
notifications | cmd+n | opens the notification center with the calendar | alerts messages that came in bell what did i miss month view
quick settings | cmd+a | opens Wi-Fi, Bluetooth, brightness, volume and night light in one little window | control center toggles panel corner
emoji panel | cmd+. | opens emojis, GIFs and symbols to put into the text | smiley emoticon heart symbol special character sticker
clipboard history | cmd+v | shows the last things you copied, to paste one of them | copied stuff earlier copies paste old
windows voice typing | cmd+h | Windows' own dictation at the cursor | speech to text microphone microsoft
snap layouts | cmd+z | shows the ways to split the screen for this window | grid three windows arrange zones
widgets | cmd+w | opens the board with news and weather | news feed board
cast to tv | cmd+k | looks for a wireless screen or TV | mirror screen wireless display miracast connect tv
second screen mode | cmd+p | chooses only this screen, duplicate, extend or second screen only | projector beamer external monitor hdmi duplicate extend
game bar | cmd+g | opens the Game Bar: record, performance, sound per app | record game fps xbox overlay
record the screen | cmd+shift+r | records a part of the screen as a video | screen recording capture video film
copy text from a picture | cmd+shift+t | marks an area and copies the text in it, also from pictures and videos | ocr extract words from image can't select text
capture a part of the screen | cmd+shift+s | marks an area and copies it as a picture | snip cut out piece
windows search | cmd+s | opens the search for apps, files and settings | look for start search
new desktop | cmd+ctrl+d | makes another virtual desktop | second workspace space
next desktop | cmd+ctrl+right | goes to the virtual desktop on the right | switch workspace other desktop
previous desktop | cmd+ctrl+left | goes to the virtual desktop on the left | switch workspace back
all open windows | cmd+tab | shows every open window and desktop | task view overview everything open
peek at the desktop | cmd+, | makes all windows see-through for a moment | look behind windows
put all others away | cmd+home | minimizes every window except this one | only this one focus
bring minimized windows back | cmd+shift+m | restores what was minimized all at once | undo show desktop
window to the other screen | cmd+shift+right | moves this window to the next monitor | second monitor external throw over
window to the first screen | cmd+shift+left | moves this window to the monitor on the left | back to laptop screen
stretch window to full height | cmd+shift+up | makes the window as tall as the screen, same width | taller top to bottom
choose the sound output | cmd+ctrl+v | opens the list of speakers and headphones and the volume of each app | switch to headphones speaker device mixer
start the magnifier | cmd+= | makes a part of the screen bigger | zoom in screen can't read tiny
magnifier smaller | cmd+- | zooms the magnifier out | zoom out
stop the magnifier | cmd+esc | closes the magnifier | zoom off stuck zoomed
narrator | cmd+ctrl+enter | starts or stops Windows reading everything aloud | screen reader blind voice that talks turn off
color filters on or off | cmd+ctrl+c | switches the color filter on or off (when that key is allowed in Settings) | gray screen black and white colorblind
live captions | cmd+ctrl+l | shows subtitles for every sound on this PC | subtitles hearing transcribe video
quick assist | cmd+ctrl+q | lets a person you trust help on this PC from far away | remote help support
menu of this window | alt+space | move, size, minimize, close by keyboard | system menu
right click by keyboard | shift+f10 | opens the menu of what is marked | context menu more options
paste without formatting | ctrl+shift+v | pastes only the text, without colors and sizes | plain text clean paste
file properties | alt+enter | size, date and details of the marked file | details info attributes
preview pane | alt+p | shows or hides the preview in File Explorer | look inside file without opening
up one folder | alt+up | goes to the folder above | parent folder back up
bookmark this page | ctrl+d | saves the web page to the bookmarks | favorite star remember page
show the bookmarks bar | ctrl+shift+b | shows or hides the bar with bookmarks | favorites bar missing
browser history | ctrl+h | the pages you visited | visited yesterday pages before
browser downloads | ctrl+j | what the browser downloaded | downloaded files list
normal page size | ctrl+0 | sets the zoom of the page back to 100 percent | reset zoom too big
search my tabs | ctrl+shift+a | finds an open tab in Chrome by its name | which tab lost tab
new private window | ctrl+shift+n | opens an incognito window (Featherfall can't see into it) | incognito inprivate
next field | tab | goes to the next box or button | jump forward
field before | shift+tab | goes back to the box or button before | jump back
end of the line | end | cursor to the end of the line | line end
whole word left | ctrl+left | cursor one word back | word back
"""

# name | target | what it is | other words
PLACES = """
recycle bin | shell:RecycleBinFolder | the folder with what was deleted | trash deleted files bin
startup folder | shell:startup | what is in here starts with Windows | autostart programs begin
apps folder | shell:AppsFolder | every installed app with its icon | all my programs list
this pc | shell:MyComputerFolder | the disks and drives | my computer c drive usb stick
network places | shell:NetworkPlacesFolder | other PCs and shared folders in the network | shared folder
recent items | shell:Recent | everything that was opened lately | last opened history files
user folder | shell:UsersFilesFolder | your own folder with everything in it | home folder profile
public folder | shell:Public | the folder all users of this PC share | shared users
fonts folder | shell:Fonts | the fonts on this PC | typefaces installed
saved pictures folder | shell:SavedPictures | the Saved Pictures folder | images
screenshots folder | shell:Screenshots | where Windows keeps screenshots | captures snips
control panel | control.exe | the old settings of Windows | classic settings
device manager | devmgmt.msc | all hardware and its drivers | driver graphics card usb not recognized hardware
disk management | diskmgmt.msc | the partitions of the disks | partition drive letter volume
computer management | compmgmt.msc | disks, users, services in one window | admin
event viewer | eventvwr.msc | what went wrong in Windows and when | crash log error why did it restart
task scheduler | taskschd.msc | tasks that Windows runs at set times | automatic scheduled
services | services.msc | programs that run in the background of Windows | background service
system information | msinfo32.exe | everything about this PC in detail | hardware bios serial model
resource monitor | resmon.exe | live use of processor, memory, disk and network | what uses my disk internet
performance monitor | perfmon.exe | graphs of how busy the PC is | counters
reliability history | perfmon.exe /rel | a calendar of crashes and updates | crashed stability
disk cleanup | cleanmgr.exe | finds files that can go to free up space | free space clean junk
optimize drives | dfrgui.exe | looks after the disks (trim, defragment) | defrag slow disk
system configuration | msconfig.exe | how Windows starts | boot safe mode
character map | charmap.exe | every letter and sign of a font | special letters accent
on-screen keyboard | osk.exe | a keyboard to click on | virtual keyboard keys broken
sound devices (old window) | control.exe mmsys.cpl | playback, recording and system sounds | speakers microphone default device beep
mouse properties | control.exe main.cpl | buttons, pointer, wheel in the old window | pointer scheme
power options | control.exe powercfg.cpl | power plans, what the lid and buttons do | lid close laptop plan
network connections | control.exe ncpa.cpl | all network adapters | ethernet adapter ip disable wifi card
programs and features | control.exe appwiz.cpl | the old list to remove programs | uninstall
internet options | control.exe inetcpl.cpl | old internet settings | proxy
system properties | control.exe sysdm.cpl | computer name, performance, restore points | restore point virtual memory rename pc
color calibration | dccw.exe | sets up the colors of this screen | screen colors wrong yellow
cleartype text tuner | cttune.exe | makes letters sharper | blurry text fuzzy fonts
printer folder | shell:PrintersFolder | printers and what they are printing | print queue stuck
"""

# settings pages of Microsoft's list that every Windows 11 has: name = address
SETTINGS = """
work or school account=workplace;email accounts=emailandaccounts;other users=otherusers;sign-in options=signinoptions;dynamic lock=signinoptions-dynamiclock;sync settings=sync;your info=yourinfo;family=family-group;installed apps=appsfeatures;
apps for websites=appsforwebsites;default apps=defaultapps;optional features=optionalfeatures;offline maps=maps;startup apps=startupapps;video playback=videoplayback;autoplay=autoplay;bluetooth and devices=bluetooth;connected devices=connecteddevices;
cameras=camera;mouse=mousetouchpad;pen and ink=pen;printers and scanners=printers;touch=devices-touch;touchpad=devices-touchpad;typing=typing;usb=usb;phone link=mobile-devices;audio accessibility=easeofaccess-audio;captions=easeofaccess-closedcaptioning;
color filters=easeofaccess-colorfilter;text size=easeofaccess-display;eye control=easeofaccess-eyecontrol;hearing devices=easeofaccess-hearingaids;contrast themes=easeofaccess-highcontrast;keyboard accessibility=easeofaccess-keyboard;magnifier=easeofaccess-magnifier;
mouse accessibility=easeofaccess-mouse;mouse pointer and touch=easeofaccess-mousepointer;narrator settings=easeofaccess-narrator;speech accessibility=easeofaccess-speechrecognition;text cursor=easeofaccess-cursor;visual effects=easeofaccess-visualeffects;
game bar settings=gaming-gamebar;game captures=gaming-gamedvr;game mode=gaming-gamemode;network status=network-status;advanced network settings=network-advancedsettings;airplane mode=network-airplanemode;mobile data and sim=network-cellular;dial-up=network-dialup;ethernet=network-ethernet;
known wifi networks=network-wifisettings;mobile hotspot=network-mobilehotspot;proxy=network-proxy;vpn=network-vpn;wifi=network-wifi;background=personalization-background;folders on start=personalization-start-places;colors=personalization-colors;dynamic lighting=personalization-lighting;fonts=fonts;
lock screen=lockscreen;personalization=personalization;start menu=personalization-start;taskbar=taskbar;text input=personalization-textinput;touch keyboard=personalization-touchkeyboard;themes=themes;device usage=deviceusage;account info access=privacy-accountinfo;activity history=privacy-activityhistory;
app diagnostics=privacy-appdiagnostics;automatic file downloads=privacy-automaticfiledownloads;calendar access=privacy-calendar;call history access=privacy-callhistory;camera access=privacy-webcam;contacts access=privacy-contacts;documents access=privacy-documents;downloads access=privacy-downloadsfolder;
email access=privacy-email;diagnostics and feedback=privacy-feedback;file system access=privacy-broadfilesystemaccess;general privacy=privacy;screen capture access=privacy-graphicscaptureprogrammatic;inking and typing personalization=privacy-speechtyping;location=privacy-location;messaging access=privacy-messaging;
microphone access=privacy-microphone;notification access=privacy-notifications;phone calls access=privacy-phonecalls;pictures access=privacy-pictures;radio control=privacy-radios;online speech recognition=privacy-speech;videos access=privacy-videos;voice activation=privacy-voiceactivation;
searching windows=search-permissions;search settings=search;volume mixer=apps-volume;sound=sound;sound devices=sound-devices;default microphone=sound-defaultinputproperties;default speaker=sound-defaultoutputproperties;about this pc=about;advanced display=display-advanced;battery=batterysaver;battery use=batterysaver-usagedetails;
clipboard=clipboard;where new things are saved=savelocations;display=display;device encryption=deviceencryption;energy recommendations=energyrecommendations;focus=quiethours;graphics=display-advancedgraphics;multitasking=multitasking;night light settings=nightlight;projecting to this pc=project;nearby sharing=crossdevice;
notifications settings=notifications;remote desktop=remotedesktop;power and sleep=powersleep;presence sensing=presence;storage=storagesense;storage sense=storagepolicies;cleanup recommendations=storagerecommendations;disks and volumes=disksandvolumes;date and time=dateandtime;region=regionformatting;language=regionlanguage;
speech=speech;activation=activation;delivery optimization=delivery-optimization;find my device=findmydevice;for developers=developers;recovery=recovery;troubleshoot=troubleshoot;windows security=windowsdefender;windows insider=windowsinsider;windows update=windowsupdate;active hours=windowsupdate-activehours;
update options=windowsupdate-options;optional updates=windowsupdate-optionalupdates;update history=windowsupdate-history
"""

# How the usual apps are used: (asked for, window in front, what to know). Joined to windows_guide.PAGES
APPS = [
    (r"\bwhatsapp\b", r"whatsapp", 'WhatsApp: open a chat with {"op":"person","who":"…"}, a file with {"op":"attach"}. The message box is "Type a message", enter sends, shift+enter = new line. Voice and video call buttons are at the top right: only when the user says call.'),
    (r"\b(?:telegram|signal|messenger|instagram)\b", r"telegram|signal|messenger|instagram", 'Chats: {"op":"person"} opens one, write in the message box at the bottom, enter sends.'),
    (r"\b(?:gmail|e-?mails?|mail to|write to|inbox)\b", r"gmail|inbox|outlook|mail", 'E-mail: a new one = {"op":"do","name":"new_email"} with to, subject and text already filled in (sends nothing). A file into it: {"op":"attach"}. Then "Send" only if the user said send. In Gmail: search box at the top, "Compose" top left, reply = "Reply" under the mail. Outlook: "New mail", "Send" top left of the mail.'),
    (r"\b(?:discord|slack|teams)\b", r"discord|slack|teams", 'Discord and Slack: ctrl+k jumps to a person or channel; Teams: the search box at the top. {"op":"person"} does this. Enter sends.'),
    (r"\b(?:spotify|song|playlist|album|artist|music)\b", r"spotify", 'Spotify: search box "What do you want to play?", then the green play button of the first result. Keys: space = play or pause, ctrl+right / ctrl+left = next or previous song. When nothing plays, use play_music.'),
    (r"\b(?:photos?|pictures?) app\b|\bcrop\b|\brotate\b", r"photos$", 'Photos app: ctrl+e edits, ctrl+r turns, the arrows go to the next picture, "Save a copy" keeps the old one.'),
    (r"\bvlc\b|\bmovie\b|\bmedia player\b", r"vlc|media player", 'VLC and Media Player: space = play or pause, f = full screen (VLC), arrows = jump, m = mute.'),
    (r"\bzoom\b|\bmeeting\b|\bmeet\b", r"zoom|meet", 'Calls: alt+a = microphone on or off, alt+v = camera on or off in Zoom; ctrl+d and ctrl+e in Google Meet. Joining or leaving only when the user says so.'),
    (r"\bgoogle (?:docs?|sheets?|slides?)\b", r"google (?:docs|sheets|slides)", 'Google Docs, Sheets, Slides: a new one = https://docs.new, https://sheets.new, https://slides.new. They save by themselves. In Docs type at the cursor; in Sheets click a cell, type, press tab or enter.'),
    (r"\b(?:explorer|this pc|drive|usb)\b", r"file explorer|this pc", 'File Explorer: ctrl+l = address, ctrl+e = search here, alt+up = folder above, ctrl+t = new tab, f2 = rename, alt+enter = properties, alt+p = preview.'),
    (r"\bsteam\b|\bepic games\b", r"steam", 'Steam: "Library" at the top, the game in the list on the left, then "Play". Buying is never done.'),
    (r"\bvs ?code\b|\bvisual studio code\b", r"visual studio code", 'VS Code: ctrl+p opens a file by name, ctrl+shift+f searches in all files, ctrl+s saves. Never type into its terminal.'),
    (r"\bpaint\b", r"paint$", 'Paint: shapes, brushes and colors are in the ribbon; drawing itself needs look_and_do. ctrl+n = new, ctrl+z = undo.'),
    (r"\bclock\b|\bstopwatch\b", r"clock$", 'Timers and alarms are Featherfall\'s own (timer, alarm). The Clock app only when the user names it.'),
]


def _rows(raw):
    return [[c.strip() for c in line.split("|")] for line in raw.strip().split("\n")]


def keys():
    """{name: keys} for the autopilot."""
    return {r[0]: re.split(r"(?<!\+)\+", r[1]) if not r[1].endswith("+") else r[1][:-1].split("+") + ["+"] for r in _rows(KEYS)}


def settings():
    return dict(x.strip().split("=") for x in re.sub(r"\s*\n\s*", "", SETTINGS).split(";") if "=" in x)


def rows():
    """(name, what it does, other words, how an AI writes it) for the catalog."""
    out = [(r[0], f"{r[2]} (key)", r[3], f'{{"op":"key","name":"{r[0]}"}}   {r[2]}') for r in _rows(KEYS)]
    out += [(r[0], r[2], r[3], f'{{"op":"do","name":"open_place","place":"{r[0]}"}}   opens {r[2]}') for r in _rows(PLACES)]
    out += [(n, "opens this page of the Windows settings, changes nothing itself", "", f'{{"op":"open","app":"ms-settings:{u}"}}   ONLY opens this settings page') for n, u in settings().items()]
    return out


@tool("open_place", "opens a special folder or a system tool of Windows: recycle bin, startup folder, device manager, disk cleanup …", "show go to folder tool system administrative", '"place":"device manager"', group="windows")
def open_place(place="", **_):
    want = re.sub(r"^(?:the|my|windows)\s+", "", str(place).lower().strip())
    all_ = {r[0]: r for r in _rows(PLACES)}
    r = all_.get(want) or next((v for k, v in all_.items() if want and (want in k or k in want)), None)
    if not r:
        return False, f"I don't know a place called {place}"
    what, _, more = r[1].partition(" ")
    if r[1].startswith("shell:"):
        what, more = r[1], ""
    if os.name == "nt":
        import winctl
        before = winctl.foreground_title()
        os.startfile(what, "open", more) if more else os.startfile(what)
        winctl.wait_for_foreground_change(before, 5.0)
    return True, f"opened {r[0]}"


@tool("new_email", "starts a new e-mail with the address, subject and text already in it; it is not sent", "write compose draft mail gmail outlook message to boss teacher letter", '"to":"sara@example.com","subject":"…","text":"…"   "to":"me" = the user\'s own address   "with":"outlook" for Outlook, else Gmail', group="web")
def new_email(to="", subject="", text="", **k):
    from urllib.parse import quote
    import apps
    to = str(to).strip()
    import carry
    if carry.SELF.fullmatch(to) or re.fullmatch(r"(?:my|your|the user'?s?) (?:own )?(?:e-?mail|mail)(?: address)?", to, re.I):
        import me
        to = me.ME.address()
        if not to:                               # nobody knows it yet: the mailbox does
            apps.open_url("https://mail.google.com/mail/u/0/#inbox")
            to = me.ME.address(9.0)
        if not to:
            return False, "I don't know your own e-mail address yet. What is it?"
    if to and not re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[a-z]{2,}(?:\s*[,;]\s*[^@\s,;]+@[^@\s,;]+\.[a-z]{2,})*", to, re.I):
        to_name, to = to, ""
    else:
        to_name = ""
    q = lambda s: quote(str(s), safe="")
    if re.search(r"outlook|hotmail|office", str(k.get("with", "")), re.I):
        url = f"https://outlook.office.com/mail/deeplink/compose?to={q(to)}&subject={q(subject)}&body={q(text)}"
    else:
        url = f"https://mail.google.com/mail/?view=cm&fs=1&to={q(to)}&su={q(subject)}&body={q(text)}"
    if len(url) > 7000:
        return False, "that text is too long for a prepared mail: open an empty one and type it in"
    apps.open_url(url)
    return True, "the new e-mail is open, nothing is sent" + (f". {to_name} is a name, not an address: type it into the To box and pick the suggestion" if to_name else "" if to else ". It has no address yet")
