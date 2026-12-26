# Featherfall

**Run your Windows PC by voice. Free, open source, and you use your own AI key.**

Say "Featherfall", then what you want. It opens and moves windows, works in your apps, handles files, changes settings, fills Excel sheets, uses web pages, draws in 3D on top of your screen and explains things.

<img src="docs/media/drag-and-drop.gif" width="720" alt="Animation: somebody says 'Featherfall, send the trip photos to Emma on WhatsApp'. The mouse picks up the file, drags it into the chat with Emma and drops it there.">

<sub>From the launch video. An animation, not a screen recording.</sub>

> **Beta.** Built and tested on one laptop so far. It makes mistakes. Please tell me about them under [Issues](https://github.com/featherfall-app/featherfall/issues).

## Install

You need Windows 10 or 11 (64-bit), 8 GB of memory or more, a microphone, about 3.5 GB of free disk space, and an AI key.

1. Download **Featherfall-Setup.exe** from the [latest release](https://github.com/featherfall-app/featherfall/releases/latest) and open it. Windows may warn you, because it doesn't know this program yet: choose **More info**, then **Run anyway**.
2. Follow the setup. It downloads about 1.2 GB, mostly the speech models, and takes 5 to 15 minutes. It needs no administrator rights, on purpose: whatever Featherfall opens has the same rights as Featherfall.
3. Paste your AI key into the window that opens.
4. Say: **"Featherfall, open Notepad."**

You'd rather see what runs? Press the green **Code** button, then **Download ZIP**, unzip it to a folder where it can stay, and double-click **Install.bat**. It does exactly the same.

**Which key?** A [Claude key](https://platform.claude.com/settings/keys) with $5 of credit is enough for a long time. A free [Groq key](https://console.groq.com/keys) makes simple things cheaper. A [Gemini key](https://aistudio.google.com/apikey) is an optional backup.

**Web pages in Chrome** work better with the small extension that comes with it: open `chrome://extensions`, turn on **Developer mode**, press **Load unpacked** and choose the folder `chrome`. Leave Developer mode on. After an update it loads the new files by itself.

**Something doesn't work?** Double-click **Check.bat**. It tests every part on your PC and says which one fails. **Start with log.bat** shows what Featherfall hears and does.

## Things to say

| | |
|---|---|
| Windows | "Put Chrome on the left and Excel on the right" · "Make the text bigger" · "Turn on night light" |
| Files | "Make a folder called Trip on my desktop" · "What's the biggest file in my downloads?" · "Undo that" |
| Apps | "Put this table into Excel and add up the prices" · "Open YouTube and play the seventh video" |
| People | "Send the budget file to Ali on WhatsApp" (it shows you what it's about to send if you didn't say "send") |
| Learning | "Explain how a jet engine works" · "Draw a heart in 3D, then take it apart" · "Quiz me on fractions" |
| Long jobs | "Find three hotels in Denver, put them with their prices into Excel, save it in a folder called Trip and attach it to an email to Sara" |

Say **"stop"** or press **Esc** twice, and everything stops.

## How it works

The short version. The long one, from the first word to the checked result, with drawings: **[Architecture](docs/ARCHITECTURE.md)**.

1. **Hearing runs on your PC.** Three speech models, from a small one that waits for the name to a strong one that decides what you said. Your voice never leaves the PC.
2. **Plain commands need no AI.** "Scroll down" or "close this window" happen at once. Each kind of command has to stay right 99 times out of 100, or it goes to the AI.
3. **Everything else goes to a quick AI**, together with a map of what your PC can do: on my laptop about 1,900 settings, tools, keys, places and apps. So it can pick the exact way instead of guessing where to click.
4. **One way into every program.** A program that quickly tells Windows where its buttons are is used through that list: free and exact. For any other one the AI gets a picture of the window, a mouse and a keyboard, like a person, and works it out by itself. No recipes for single apps. (Word, Excel, PowerPoint and Chrome can also be used directly.)
5. **A quick AI works, a strong one helps.** The quick one hands over when it's unsure or stuck. Featherfall also hands over by itself when nothing changes on the screen or a check fails.
6. **Long jobs are shared.** A strong AI makes the plan, a quick one works, and another one checks every part while the next one is already running. Nothing is sent or deleted before all checks are back.

## What it costs

Featherfall is free. You pay the AI company for what you use. My estimates:

| | AI calls | about |
|---|---|---|
| "Scroll down", things it has learned | none | $0 |
| A simple command | 1 small one | $0.0002 to $0.0006 |
| A task inside an app | 2 small ones | $0.001 |
| Working by eye and mouse | 5 or 6 looks | $0.005 |
| A long job with five parts | a strong one and many small ones | $0.02 |

Every kind of task has a limit and stops there.

## Privacy

- There is no Featherfall server. Requests go straight from your PC to the AI company whose key you use.
- A request can include your words, the names of open windows, buttons and files, the text of the page or document you ask about, and sometimes a picture of the screen.
- Pictures of the screen are never saved, and the log counts every one that goes to Claude. Private browser windows, banks and password managers are left out.
- Your keys are in the password store of your Windows account, not in a file.
- It remembers what you tell it ("my sister is called Anna"), and your own e-mail address when your mailbox is open, in a file on your PC. Say **"forget everything"** to erase it.

More about that: [PRIVACY.md](PRIVACY.md).

## What it won't do

- Type passwords, codes or card numbers, pay, or trade.
- Delete for good. "Delete" means the Recycle Bin.
- Send, buy or delete something you didn't ask for. It asks first.
- Run programs or scripts that an AI wrote.

## How good is it?

In my last big test, computer voices spoke 325 commands to it on my laptop, and about 92 out of 100 worked. Real people with real microphones may see different results. The newest part, working by eye and mouse, did 3 of 3 jobs in a chat program that was invented for the test, and sent a file in a real one. Long jobs with many parts have hardly been tried yet.

All the numbers, also the bad ones, and what still goes wrong: **[How it was tested](docs/TESTING.md)**.

You can run the tests yourself: `brain/selftest.py` for everything, `brain/hands.py --test` for the eyes. `brain/hands.py --new` lets it work in a made-up chat program that it has never seen.

## Remove it

Windows **Settings > Apps > Featherfall > Uninstall**. If you used the ZIP: double-click **Uninstall.bat**, then delete the folder.

## Who made this

A student developer, with a lot of help from Claude. The code is under the [MIT license](LICENSE). The speech models and other parts have their own licenses, listed in [NOTICE.md](NOTICE.md).

Featherfall is an independent project. It is not connected to Anthropic, OpenAI, Google, Groq or Microsoft.
