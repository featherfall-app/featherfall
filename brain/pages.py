"""Settings that Windows only offers on a page: where the page is and which control does it.
Featherfall opens the page, moves that one control, and reads it back. If the control isn't there, it says so.

name | what it is | other words for it | page | control on the page (/ = or) | kind | values
kinds: switch (on/off), slider (number), choice (pick from a list), button, page (only opens it)
"""
RAW = """
text size | how big text is everywhere in Windows, 100 to 225 percent | bigger smaller letters font words larger read easier eyes | easeofaccess-display | Text size | slider | 100-225
display scale | how big everything on the screen is: apps, icons, text, taskbar | zoom bigger smaller everything tiny huge scaling percent | display | Scale / Change the size of text, apps, and other items | choice | 100%, 125%, 150%, 175%, 200%
screen resolution | how many pixels the screen shows | sharper blurry pixels display quality | display | Display resolution | choice | as listed
screen direction | turns the picture on the screen | rotate portrait landscape upside down orientation | display | Display orientation | choice | Landscape, Portrait, Landscape (flipped), Portrait (flipped)
night light | warmer colors that are easier on the eyes at night | blue light yellow orange sleep evening eyes tired | nightlight | Turn on now / Turn off now | button |
night light schedule | turns night light on by itself every evening | automatic sunset sunrise warm colors | nightlight | Schedule night light | switch |
refresh rate | how often per second the screen renews its picture | smoother hertz hz gaming 60 120 144 | display>Advanced display | Choose a refresh rate / Refresh rate | choice | as listed
hdr | brighter highlights and richer colors on screens that can do it | high dynamic range video | display-hdr | Use HDR | switch |
second screen | settings for more than one display | extend duplicate monitor external detect | display | Multiple displays | page |
do not disturb | stops notifications from popping up | silence quiet no popups focus notifications off block | notifications | Do not disturb | switch |
notifications | messages from apps that pop up | alerts banners popups annoying turn off | notifications | Notifications | switch |
notification sound | the sound when a notification comes in | ding ping noise | notifications | Allow notifications to play sounds / play sounds | switch |
output device | where the sound comes out: speakers, headphones, TV | switch audio headphones speakers wrong device change sound | sound | Choose where to play sound | page |
microphone | which microphone is used and how loud it is | input device mic volume record not hearing me | sound | Choose a device for speaking or recording | page |
mono sound | plays left and right sound in both ears | one ear headphone balance hearing | easeofaccess-audio | Mono audio | switch |
volume per app | makes one app louder or quieter than the others | mixer different volumes only spotify quieter | apps-volume | Volume mixer | page |
bluetooth | wireless connection for headphones, mouse, keyboard | connect pair wireless airpods earbuds | bluetooth | Bluetooth | switch |
add bluetooth device | connects new headphones, mouse or phone | pair connect airpods earbuds keyboard new device | bluetooth | Add device / Add Bluetooth or other device | button |
wifi | wireless internet on or off | wireless network internet connection turn off | network-wifi | Wi-Fi | switch |
airplane mode | turns off all wireless at once | flight mode no signal plane | network-airplanemode | Airplane mode | switch |
mobile hotspot | shares this PC's internet with your phone | share internet tethering phone connection | network-mobilehotspot | Mobile hotspot | switch |
vpn | private network connections | hide location private network work school | network-vpn | VPN | page |
proxy | network proxy | proxy server manual setup | network-proxy | Proxy | page |
data usage | how much internet each app used | megabytes gigabytes traffic limit metered | datausage | Data usage | page |
battery saver | makes the battery last longer | energy saver save power low battery longer | batterysaver | Always use energy saver / Energy saver / Battery saver / Turn energy saver on | switch |
power mode | best speed or best battery life | performance faster efficiency balanced high performance slow laptop | powersleep | Power mode / Plugged in / On battery | choice | Best power efficiency, Balanced, Best performance
storage | what takes up space on the drive | disk full free space clean temporary files | storagesense | Storage | page |
storage sense | cleans up temporary files by itself | automatic cleanup free space junk | storagepolicies | Automatic User content cleanup / Storage Sense | switch |
temporary files | removes files Windows doesn't need | junk cache cleanup free space | storagesense | Temporary files | page |
clipboard history setting | keeps more than one copied thing | copy several items remember copies | clipboard | Clipboard history | switch |
snap windows | puts windows side by side when dragged to the edge | dock split arrange windows edges | multitasking | Snap windows | switch |
wallpaper settings | desktop background: picture, color or slideshow | desktop picture slideshow background image | personalization-background | Personalize your background | choice | Picture, Solid color, Slideshow, Windows spotlight
accent color | the color of buttons and window borders | theme color highlight personalize pink blue green | personalization-colors | Accent color | choice | Automatic, Manual
taskbar color | shows the accent color on Start and the taskbar | colored taskbar start | personalization-colors | Show accent color on Start and taskbar | switch |
title bar color | shows the accent color on window borders | colored windows borders | personalization-colors | Show accent color on title bars and windows borders / Show accent color on title bars | switch |
theme | a set of background, colors and sounds | look style appearance desktop theme | themes | Themes | page |
lock screen | picture and messages before you sign in | login picture sign in background | lockscreen | Personalize your lock screen | choice | Windows spotlight, Picture, Slideshow
start menu | what the Start menu shows | start button recent recommended pinned | personalization-start | Start | page |
recent items in start | shows recently opened files in Start and File Explorer | recommended history files hide recent privacy | personalization-start | Show recommended files in Start, recent files in File Explorer, and items in Jump Lists / Show recommended files / Show recent items / Show recently opened items | switch |
taskbar | what is on the taskbar and how it behaves | bottom bar icons system tray corner | taskbar | Taskbar | page |
hide taskbar badges | shows little numbers on taskbar apps | red numbers unread count badge | taskbar | Show badges on taskbar apps / Show badges | switch |
fonts | installed fonts | typefaces letters install font | fonts | Fonts | page |
default apps | which program opens which file or link | default browser open with pdf always change program | defaultapps | Default apps | page |
installed apps | list of all apps, to remove or change them | uninstall delete program remove app software | appsfeatures | Installed apps | page |
startup apps setting | turns apps off that start with Windows | boot faster start slowly stop opening automatically startup spotify opens by itself | startupapps | Startup Apps | page |
optional features | extra parts of Windows | add feature install component | optionalfeatures | Optional features | page |
windows update | looks for updates | update upgrade new version patches | windowsupdate | Check for updates / Check again / Retry | button |
pause updates | stops updates for a while | stop delay updates restart annoying | windowsupdate | Pause updates / Pause for 1 week | page |
active hours | when Windows may not restart for updates | restart time schedule work hours | windowsupdate-activehours | Active hours | page |
recovery | repairs or resets the PC | reset factory repair broken go back | recovery | Recovery | page |
troubleshoot | finds and fixes problems | fix problem not working repair internet sound printer | troubleshoot | Other troubleshooters | page |
activation | whether Windows is activated | license product key genuine | activation | Activation state | page |
about this pc | name and hardware of the PC | specs device name model rename computer | about | Rename this PC | page |
find my device | shows where a lost laptop is | lost stolen locate laptop | findmydevice | Find my device | page |
time zone | which time zone the clock uses | clock wrong time country travel | dateandtime | Time zone | choice | as listed
automatic time zone | sets the time zone by itself | clock travel automatically | dateandtime | Set time zone automatically | switch |
automatic time | sets the clock by itself | clock wrong sync | dateandtime | Set time automatically | switch |
windows language | the language of Windows and the keyboards | change language urdu english arabic add keyboard | regionlanguage | Add a language | page |
region | country and how dates and numbers look | date format country | regionformatting | Country or region | page |
typing suggestions | suggests words while you type | autocomplete predict text suggestions keyboard | typing | Show text suggestions when typing on the physical keyboard | switch |
autocorrect | corrects misspelled words by itself | spelling fix typos automatically | typing | Autocorrect misspelled words | switch |
touchpad | the touchpad on or off | trackpad disable laptop pad while mouse | devices-touchpad | Touchpad | switch |
touchpad speed | how fast the pointer moves with the touchpad | trackpad sensitivity cursor | devices-touchpad | Cursor speed | slider | 1-10
touchpad gestures | what swipes with three or four fingers do | trackpad swipe fingers | devices-touchpad | Three-finger gestures | page |
mouse | mouse button, pointer speed and wheel | mouse settings | mousetouchpad | Mouse | page |
scroll direction | which way the page moves when you scroll | reverse inverted natural scrolling backwards wrong way | mousetouchpad | Scrolling direction | choice | Down motion scrolls down, Down motion scrolls up
printers | adds or removes a printer | print device scanner connect not printing | printers | Add device | page |
usb | warnings about USB devices | usb stick port charging | usb | USB | page |
autoplay | what happens when you put in a USB stick | usb opens automatically memory card | autoplay | Use AutoPlay for all media and devices | switch |
pen | pen and ink | stylus handwriting | pen | Pen | page |
your account | your name and picture in Windows | profile photo user | yourinfo | Your info | page |
sign-in options | PIN, fingerprint, face and password | login pin password face fingerprint hello change | signinoptions | Ways to sign in | page |
dynamic lock | locks the PC when you walk away with your phone | lock automatically away | signinoptions | Allow Windows to automatically lock your device when you're away / Dynamic lock | switch |
other users | adds people to this PC | family child account second user guest | otherusers | Add account | page |
email accounts | mail accounts used by apps | outlook google account add | emailandaccounts | Add an account | page |
windows backup | saves files and settings to the cloud | onedrive backup sync | backup | OneDrive folder syncing | page |
game mode | gives games more power | gaming fps faster games | gaming-gamemode | Game Mode | switch |
game bar | records and shows game info | xbox record clip | gaming-gamebar | Allow your controller to open Game Bar | page |
screen recording settings | where recordings go and their quality | captures clips record screen video | gaming-gamedvr | Captures | page |
color filters | changes colors for color blindness or grayscale | black and white gray colorblind red green | easeofaccess-colorfilter | Color filters | switch |
contrast themes | strong contrast colors | high contrast easier to see black background | easeofaccess-highcontrast | Contrast themes | choice | None, Aquatic, Desert, Dusk, Night sky
visual effects | transparency and animation of Windows | animation effects always show scrollbars | easeofaccess-visualeffects | Animation effects | switch |
always show scrollbars | scroll bars never hide | scrollbar disappears thin | easeofaccess-visualeffects | Always show scrollbars | switch |
sticky keys | press Shift, Ctrl or Alt one after another | one hand keyboard shortcuts popup shift five times | easeofaccess-keyboard | Sticky keys | switch |
filter keys | ignores short or repeated key presses | double letters shaking hands | easeofaccess-keyboard | Filter keys | switch |
toggle keys | a sound when you press Caps Lock | beep caps lock num lock | easeofaccess-keyboard | Toggle keys | switch |
mouse keys | moves the mouse with the number keys | no mouse broken numpad keyboard control | easeofaccess-mouse | Mouse keys | switch |
flash for sounds | flashes the screen when a notification comes | deaf visual alert blink | easeofaccess-audio | Flash my screen during audio notifications / Flash my screen when I receive a notification | choice | Never, Flash the title bar of the active window, Flash the active window, Flash the entire screen
voice access | controls Windows with your voice | speech control hands free | easeofaccess-speechrecognition | Voice access | page |
eye control | controls the PC with your eyes | eye tracking | easeofaccess-eyecontrol | Eye control | page |
location | lets apps know where you are | gps where am i tracking privacy | privacy-location | Location services | switch |
camera access | which apps may use the camera | webcam privacy block zoom not working | privacy-webcam | Camera access | page |
microphone access | which apps may use the microphone | mic privacy block listening | privacy-microphone | Microphone access | page |
advertising id | lets apps show ads made for you | ads tracking privacy personalized follow me | privacy-general | Let apps show me personalized ads by using my advertising ID / Advertising ID / Personalized ads | switch |
search history | what Windows search remembers | privacy delete searches | search-permissions | Search history on this device / Search history / Save search history | switch |
windows security | virus protection and firewall | antivirus defender scan virus malware firewall | windowsdefender | Open Windows Security | page |
multitasking | snapping, desktops and alt tab | alt tab virtual desktops title bar shake | multitasking | Multitasking | page |
shake to minimize | shake a window to minimize all the others | title bar window shake | multitasking | Title bar window shake | switch |
phone link | connects your phone with the PC | android iphone messages phone connect | mobile-devices | Phone Link | page |
"""
# Windows' own names for its pages -> how to open them (documented by Microsoft). Pages not in here are left out.
URI = dict(x.split("=") for x in """About=about AccountsEmailApp=emailandaccounts AccountsPicture=yourinfo AccountsSync=sync Activate=activation AdvancedSystemSettings=developers AppsDefaults=defaultapps
AppsForWebsites=appsforwebsites AppsNotifications=notifications Audio=sound Background=personalization-background Clipboard=clipboard Colors=personalization-colors DeviceEncryption=deviceencryption
DevicesCameras=camera DevicesMobileDevices=mobile-devices DevicesPen=pen DevicesPrinters=printers DevicesTouch=devices-touch DevicesTouchpad=devices-touchpad EaseOfAccessAudio=easeofaccess-audio
EaseOfAccessClosedCaptioning=easeofaccess-closedcaptioning EaseOfAccessColorFilter=easeofaccess-colorfilter EaseOfAccessEyeGaze=easeofaccess-eyecontrol EaseOfAccessHearingAids=easeofaccess-hearingaids
EaseOfAccessHighContrast=easeofaccess-highcontrast EaseOfAccessKeyboard=easeofaccess-keyboard EaseOfAccessMagnifier=easeofaccess-magnifier EaseOfAccessMouse=easeofaccess-mouse EaseOfAccessMousePointer=easeofaccess-mousepointer
EaseOfAccessNarrator=easeofaccess-narrator EaseOfAccessSpeechRecognition=easeofaccess-speechrecognition EaseOfAccessTextCursor=easeofaccess-cursor EaseOfAccessTextSize=easeofaccess-display EaseOfAccessVisualEffects=easeofaccess-visualeffects
FindMyDevice=findmydevice Fonts=fonts GameBar=gaming-gamebar GameDVR=gaming-gamedvr GameMode=gaming-gamemode InstalledApps=appsfeatures LockScreen=lockscreen LockScreenOld=lockscreen Maps=maps MultiTasking=multitasking
NetworkAirplaneMode=network-airplanemode NetworkDialup=network-dialup NetworkEthernet=network-ethernet NetworkManageAdapterOptions=network-advancedsettings NetworkMobileHotspot=network-mobilehotspot NetworkProxy=network-proxy
NetworkVPN=network-vpn NetworkWiFi=network-wifi NetworkWorkplace=workplace OptionalFeatures=optionalfeatures OtherUsers=otherusers PCSystemAutoPlay=autoplay PCSystemBluetooth=bluetooth PCSystemDevices=bluetooth
PCSystemDeviceSettings=mousetouchpad PCSystemDisplay=display PersonalizationTextInput=personalization-textinput PowerAndBattery=powersleep PrivacyActivityHistory=privacy-activityhistory PrivacyCalendar=privacy-calendar
PrivacyCallHistory=privacy-callhistory PrivacyContacts=privacy-contacts PrivacyDocuments=privacy-documents PrivacyDownloadsFolder=privacy-downloadsfolder PrivacyEmail=privacy-email PrivacyGeneral=privacy PrivacyLocation=privacy-location
PrivacyMessaging=privacy-messaging PrivacyMicrophone=privacy-microphone PrivacyMusicLibrary=privacy-musiclibrary PrivacyNotifications=privacy-notifications PrivacyPhoneCall=privacy-phonecalls PrivacyPictures=privacy-pictures
PrivacyRadios=privacy-radios PrivacySpeech=privacy-speech PrivacyTasks=privacy-tasks PrivacyVideos=privacy-videos PrivacyVoiceActivation=privacy-voiceactivation PrivacyWebcam=privacy-webcam RemoteDesktop=remotedesktop
RestoreMusUpdate=windowsupdate RestoreOneBackup=backup RestoreRestore=recovery SearchPermissionsAndHistory=search-permissions SignInOptions=signinoptions Speech=speech Start=personalization-start Start2=personalization-start
Startup=startupapps StorageSenseStorageOverview=storagesense Taskbar=taskbar Themes=themes TimeRegionDateTime=dateandtime TimeRegionLanguage=regionlanguage TimeRegionSpelling=typing TimeRegionKeyboard=typing
Troubleshoot=troubleshoot Usb=usb UserIntent=deviceusage Video=videoplayback WindowsDefender=windowsdefender WorkAccess=workplace YourFamilyGroup=family-group""".split())
KIND = {"switch": '"value":"on"', "slider": '"value":{lo}', "choice": '"value":"{one}"', "button": "", "page": ""}
RISKY = {"recovery", "windows security", "sign-in options"}


def load():
    out = []
    for row in RAW.strip().splitlines():
        name, about, words, page, control, kind, values = (x.strip() for x in row.split("|"))
        out.append({"name": name, "about": about, "words": words, "page": page, "controls": [c.strip() for c in control.split(" / ")], "kind": kind, "values": values})
    return out
