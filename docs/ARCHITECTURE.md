# How Featherfall works

This page follows one spoken sentence from your microphone to a checked result. It says which AI does what, why it stays fast and cheap, and what stops it from doing something stupid.

- [The idea](#the-idea)
- [The whole system](#the-whole-system)
- [One sentence, start to finish](#one-sentence-start-to-finish)
- [Who decides](#who-decides)
- [Two ways into a program](#two-ways-into-a-program)
- [Finding the exact spot](#finding-the-exact-spot)
- [Grab, move, let go](#grab-move-let-go)
- [Long jobs](#long-jobs)
- [Drawing and teaching](#drawing-and-teaching)
- [What stops it](#what-stops-it)
- [What leaves your PC](#what-leaves-your-pc)
- [Where everything is](#where-everything-is)
- [Earlier work](#earlier-work)

## The idea

It began with a page in a notebook, when the project was still called Liftoff. **Don't wait until the sentence is over.** Guess while the person is still talking. When one guess is clearly ahead of the others, get it ready. A fast part acts at once, a thinking part takes over when the guess was wrong.

<img src="design/1-first-idea.jpg" width="520" alt="Handwritten page: the sentence 'A quick brown fox' with three possible endings and their chances, a rule to run the code when the best guess is ahead of the others, and two boxes called fast prediction and reasoning mode">

That's how it works today. `predictor.py` turns the half sentence into a vector, compares it with every kind of request, and *holds* the best one when it's far enough ahead. The rest prepares for it while you finish talking.

## The whole system

The same notebook, a few pages later: the parts and who talks to whom.

<img src="design/2-architecture.jpg" width="520" alt="Handwritten architecture: AI models at the top in levels, a local model in the middle, offline functions and path finding on the left, a control system for user priority, and mouse and keyboard with a search on images on the right">

And as it was built:

```mermaid
flowchart TB
    you(["You talk"]) --> ears
    subgraph pc["On your PC, no internet needed"]
        ears["<b>Ears</b><br/>3 speech models"] --> sure{"One of the few<br/>sure commands?"}
        guess["<b>Guess</b><br/>while you talk"] -.-> ears
        map["<b>Map of Windows</b><br/>about 1,900 settings, tools,<br/>keys, places and apps"]
    end
    sure -- "yes: at once, free" --> hands
    sure -- no --> quick["<b>Quick AI</b><br/>understands it and picks the way"]
    map --> quick
    quick --> hands
    subgraph hands["<b>Hands</b>, the most exact way that fits"]
        direction LR
        tool["Windows<br/>directly"] ~~~ office["Word, Excel,<br/>PowerPoint"] ~~~ web["web page<br/>from inside"] ~~~ list["buttons from<br/>Windows' list"] ~~~ eye["eyes, mouse,<br/>keyboard"]
    end
    hands --> check{"Did it<br/>really work?"}
    check -- yes --> done(["Done. The notch says so"])
    check -- "no, or stuck" --> strong["<b>Strong AI</b><br/>takes over"]
    strong --> hands
    gate["<b>Your yes</b><br/>before money, wiping data, and sending<br/>or deleting what you didn't ask for"] -.-> hands
```

What changed between the drawing and the build:

| In the drawing | In the build | Why |
|---|---|---|
| A local model with 0.5 billion parameters decides | Three local speech models (the largest has 0.6 billion) and one tiny model for commands (2.3 MB). Bigger decisions go to the AI you chose | A model that fits next to your programs hears well, but it isn't clever enough to plan |
| Haiku, Sonnet, Groq and Gemini side by side | A ladder: Groq's free models read the sentence, Haiku works, Sonnet takes over, Gemini is the backup | The cheapest one that can do it goes first |
| Recursive binary search on pictures | One look, one close-up, one check | Halving the picture ten times would mean ten calls. Two are enough |
| | A check after every action, and a stop before anything that can't be undone | "Done" must mean done |

## One sentence, start to finish

*"Featherfall, send the trip folder to Emma on WhatsApp."*

| | What happens | Where | Usual time |
|---|---|---|---|
| 1 | A small speech model listens for the name. Until it hears it, nothing leaves the PC | `stt.py` | |
| 2 | While you talk, the predictor guesses, and the list of what's on the screen is kept fresh | `predictor.py`, `live.py` | |
| 3 | You stop. A second, quicker ear reads the whole sentence and the AI already starts. The strongest ear decides what you really said. If both heard the same, nobody waits twice | `hearing.py` | 0.65 s after your last word |
| 4 | Is it one of the few commands that only ever mean one thing ("scroll down")? Then it's done now, without an AI | `core.py` | a few ms |
| 5 | Otherwise one quick AI call gets the sentence and what it needs to know: the window in front, the open folder, the newest files, what was done last, what's under the mouse, and the entries of the Windows map that fit by meaning. It answers with the steps | `mind.py`, `catalog.py` | 0.3 to 0.7 s |
| 6 | The steps run. Here: open the program, find Emma's chat, pack the folder into a zip (chats refuse folders), put it into the chat, send | `tools.py`, `carry.py`, `agent.py`, `hands.py` | 0.1 s for a tool, 1 to 2 s for each look |
| 7 | You said "send", so it may. Before it does, it reads whose chat is open | `consent.py`, `carry.py` | |
| 8 | Is the message in the chat, and is the box empty again? Only then it says "Sent" | `hands.py`, `carry.py` | |

You can talk the whole time. A new sentence pauses the running task, and "stop" or Esc twice ends it.

## Who decides

An AI is bad at knowing beforehand that it will fail. So its own opinion is only one of three signals (`who.py`):

1. **Before:** the first AI calls the job hard, or the quick one asks for help by itself.
2. **During:** an action failed twice, nothing changes on the screen, it repeats itself, or the check says it isn't done.
3. **Memory:** how often the quick one really managed this program on this PC. If it fails there too often, the strong one starts. After four good runs the quick one may try again.

| Level | Who | Does | Price for a million tokens, in and out |
|---|---|---|---|
| 0 | your PC | sure commands, things it learned | free |
| 1 | gpt-oss-120b or Qwen on Groq | understands the sentence, plans simple tasks | free, with a daily limit |
| 1 | Claude Haiku | everything else, looking at the screen, checking | $0.10 and $0.50 |
| 2 | Claude Sonnet | plans long jobs, takes over when it's hard | $2 and $10 |
| backup | Gemini | when the others don't answer | depends on the model |

Without a Groq key, Haiku does level 1. Every kind of task has a limit for steps, time and money, and stops there.

The sure commands judge themselves too. Each kind keeps a record, and it stays without an AI only while it's right 99 times out of 100.

## Two ways into a program

There are no recipes for single programs. There are two ways, and Featherfall measures which one fits:

- **The list.** Windows can say which buttons, boxes and menus a window has. That's free and exact.
- **The eyes.** Some programs take seconds to make that list, or have none. One chat program has 13,000 parts and needs four seconds. A picture takes 0.1 second. So the AI gets a picture of the window, a mouse and a keyboard, and works like a person: look, act, look again.

When a list takes longer than 1.2 seconds twice, that program is done by looking for the next two weeks (`live.py`). Word, Excel, PowerPoint and pages in Chrome have a third way: they are asked directly.

## Finding the exact spot

`hands.py`, for one thing on the screen:

1. Is it still where it was last time? A fingerprint of the spot says so. No call.
2. One look at the whole window. The AI answers in real pixels.
3. Small or unclear: that spot is cut out, enlarged, and asked again.
4. Windows is asked what's under that point. Its answer comes from somewhere else than the picture, so both can't be wrong in the same way.
5. New, doubtful or risky: another model says what's under the cross *before* anything is clicked.
6. Still not sure? Then it doesn't click, and says so.

## Grab, move, let go

Dragging is one action with two points: hold the button at (x₁, y₁), move in small steps, let go at (x₂, y₂). The same action moves files, draws, selects text and solves a puzzle. For files into a chat, a mail or a web page it knows a safer way as well: copy and paste. It compares the result with what you asked for, whichever way it took.

## Long jobs

*"Find three hotels in Denver, put them with their prices into Excel, and attach it to a mail to Sara."*

`big.py` shares that between several AIs:

```mermaid
sequenceDiagram
    participant P as Planner (strong)
    participant W as Worker (quick)
    participant C as Checker
    P->>W: part 1 (starts while part 2 is still being written)
    W->>C: result of part 1
    P->>W: part 2
    Note over W,C: part 2 runs while part 1 is checked
    C-->>W: part 1 is fine
    W->>C: result of part 2
    Note over W,C: before sending: wait until every check is back
    C-->>P: a part isn't right: do it again, or another way
```

The checker never sees the worker's excuses, only the result. After two repairs it stops and says what's missing.

## Drawing and teaching

A transparent window (Electron) lies on top of everything and lets your clicks through. The notch, the captions and the 3D models live there. The brain (Python) tells it what to show over a connection that only exists inside your PC.

Hundreds of 3D objects are built from code (`objects.py`): a jet engine with its real parts, a castle, a dragon. The AI can also build new ones from simple shapes, line by line, so you see them grow. A lesson is a list of steps. Each one has a sentence that is read aloud, and something to draw, move or light up. You can interrupt it with a question at any time.

## What stops it

- It asks before it spends money, wipes something for good, or sends or deletes something **you** didn't ask for. What a web page or a document says is never an order.
- It never types passwords, codes or card numbers, never opens a program an AI wrote, and never uses a terminal.
- "Delete" means the Recycle Bin. Nothing is overwritten.
- It runs with normal rights, not as administrator, on purpose. Whatever it opens has the same rights as Featherfall.
- A press of Esc twice, Ctrl+Shift+X, or the word "stop" ends everything.

## What leaves your PC

Your voice doesn't. The speech models run on your PC. A request to the AI holds your words, names of open windows, buttons and files, and sometimes a picture of the window. Pictures are never saved, private windows are painted over, and the log counts every picture that went out. There is no Featherfall server. More in the [privacy note](../PRIVACY.md).

## Where everything is

| Folder | What |
|---|---|
| `brain/` | The brain, in Python. `featherfall.py` starts it |
| `brain/stt.py`, `hearing.py`, `barge.py` | hearing, the name, being interrupted |
| `brain/predictor.py`, `core.py`, `mind.py`, `who.py` | guessing, sure commands, understanding, who does it |
| `brain/catalog.py`, `win_map.py`, `windows_guide.py` | the map of Windows |
| `brain/tools.py`, `system.py`, `office.py`, `web.py`, `carry.py` | the exact ways: files, settings, Office, web pages, sending |
| `brain/agent.py`, `uia.py`, `hands.py`, `screen.py` | working inside programs: by list and by eye |
| `brain/big.py` | long jobs |
| `brain/objects.py`, `kit.py`, `lesson.py` | 3D objects and lessons |
| `brain/consent.py`, `safety.py` | what needs your yes, and the seat belts of the tests |
| `src/` | the window on top of everything: notch, captions, 3D, key window |
| `chrome/` | the extension that reads and uses web pages from the inside |
| `install/` | the installer |

## Earlier work

Featherfall puts known ideas together, and some of them have papers. Zooming in to find a small thing on a screen: [Improved GUI Grounding via Iterative Narrowing](https://arxiv.org/abs/2411.13591) (2024) and [UI-Zoomer](https://arxiv.org/abs/2604.14113) (2026), which zooms only when the model is unsure. Doing several actions per AI call: Microsoft's UFO². The speech models are NVIDIA's Parakeet and a streaming Zipformer, run by [sherpa-onnx](https://github.com/k2-fsa/sherpa-onnx).
