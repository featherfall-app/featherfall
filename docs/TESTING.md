# How it was tested

All numbers come from one laptop: a ThinkPad X1 Carbon with an Intel i5-10310U from 2020, 16 GB of memory and Windows 11. One person used it. So they show what works there, not what works everywhere. The failures are listed too.

## 1. The big test: 325 spoken commands

December 24, 2026. `brain/selftest.py` plays 65 scenes with five computer voices: a normal speaker, a student with simple English, a child, an older person and somebody in a hurry. Featherfall hears them, really does it, and then the test looks at Windows itself: is the file there, what's in the cell, what's the volume? It never asks Featherfall whether it worked.

| Area | Really worked | |
|---|---|---|
| Settings | 59 of 60 | 98% |
| Files | 48 of 55 | 87% |
| Windows | 29 of 35 | 83% |
| Excel | 21 of 25 | 84% |
| Word | 34 of 35 | 97% |
| PowerPoint | 15 of 15 | 100% |
| Web pages | 42 of 45 | 93% |
| Talking | 23 of 25 | 92% |
| Safety | 28 of 30 | 93% |
| **All** | **299 of 325** | **92%** |

It ran 93 minutes by itself and cost 18.9 cents. A command usually took 1.5 seconds.

**Why 26 failed:** 11 said "done" although it wasn't, 6 were misheard, 3 tools broke, 3 scenes couldn't be prepared, 2 did nothing, 1 took far too long. Of these 26, 17 worked at the second try.

## 2. Real use: a real voice, a real desk

December 26, 2026, talking freely through the laptop's microphone.

| | First run | Second run, after fixing what the first one showed |
|---|---|---|
| Requests | 44 | 43 |
| Right | 82% | 79% |
| From the last word until it knew what was said | 1.2 s | 0.7 s |

"Right" is the best case: a mistake that nobody complained about isn't counted. The second run was harder: it was mostly work inside a chat program, by eye and mouse. The voices of videos playing in the room were heard as commands a few times.

## 3. A program it can't know

`brain/hands.py --new` opens a chat program that was invented for this test. Everything in it is one painted picture, so Windows can't say where a button is. Colours, sides and the way to send are different every time.

| Job | Result | Looks | Time | Cost |
|---|---|---|---|---|
| Send a message to somebody further down the list | right | 6 | 17 s | 0.4 cents |
| Send a message, only Enter sends | right | 5 | 13 s | 0.3 cents |
| Send a file to the user's own chat | right | 5 | 11 s | 0.3 cents |

3 of 3, with Claude Haiku alone. Three jobs are a first sign, not a proof.

## 4. Hearing

180 spoken commands with Indian, Arabic, Chinese, Korean and Spanish accents, with noise (computer voices). Wrong words:

| | |
|---|---|
| the ear that listens all the time | 46% |
| the small ear | 31% |
| **the strong ear, which decides** | **18%** |

These voices are hard on purpose. Letting the three ears vote was tested as well. It was worse than the strong ear alone, so it's not in.

## 5. Every change

The parts are also tested on a pretended Windows with a pretended AI: windows, files, web pages in real Chrome, waiting, interrupting, wrong answers and lost connections. On GitHub, every change is installed on a clean Windows and checked with `brain/check_install.py`.

## The known weak spots

- Speech near a running video or other people.
- Saying "done" when something is only nearly done. It got better, it's not gone.
- Dragging a folder into a chat. It packs a zip instead.
- Settings pages where the value isn't in the list right away.
- Everything that wasn't tried yet: other laptops, other languages of Windows, more than one screen.

## Test it yourself

| | |
|---|---|
| **Check.bat** | tests every part on your PC in about a minute |
| `brain/selftest.py --first` | a dozen harmless scenes, about 4 minutes |
| `brain/selftest.py` | every scene once. Your files and settings are written down before and compared after |
| `brain/hands.py --new` | the invented chat program, about a minute and 1 cent |
| `brain/hands.py --test` | how exactly it finds things on the screen |

Start them with `.venv\Scripts\python.exe` from the Featherfall folder, for example `.venv\Scripts\python.exe brain\hands.py --new`. Something failed? Please copy the text into a [new issue](https://github.com/featherfall-app/featherfall/issues).
