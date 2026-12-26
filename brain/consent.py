"""When does Featherfall need a yes from you? Never a hotkey: you just say "yes" or "no".

What you asked for out loud is already permission: "send it to Ali" sends, "delete this file" deletes, "install Spotify"
installs. It asks (one spoken question) only for things that cost money, wipe data for good, or run in a terminal,
and for sending or deleting something you did NOT ask for (a web page could try to trick the AI into that).
"""
import re

MONEY = re.compile(r"\b(buy|pay|purchase|check ?out|place (?:your |the )?order|order now|transfer|donate|subscribe|book now|confirm (?:payment|order|purchase))\b", re.I)
WIPE = re.compile(r"\b(empty (?:the )?(?:recycle|trash|bin)|format|factory reset|reset (?:this|your) (?:pc|computer)|erase|wipe|delete (?:forever|permanently|all|account)|permanently delete)\b", re.I)
# risky word on the button -> words in your request that already mean it
SAID = [
    (r"\b(send|reply all|reply|post|publish|submit|share|tweet)\b",
     r"\b(send|reply|respond|post|publish|submit|share|tweet|message|text|email|e-mail|mail|tell|comment|hand in|turn in|conversation with|keep (?:chatting|talking)|(?:press|pressing|hit|hitting) enter)\b"),
    (r"\b(delete|remove|discard|don'?t save|uninstall|clear all)\b", r"\b(delete|remove|discard|get rid|uninstall|don'?t save|clear|throw away|trash)\b"),
    (r"\b(install|download)\b", r"\b(install|download|get|set ?up|update|save)\b"),
    (r"^\W*print(?:ing)?\b(?! (?:preview|layout|screen))", r"\b(?:print(?:s|ed|ing|out|er)?|hard copy|on paper)\b"),         # paper and ink: "shrink it" was once heard as print
    (r"\b(sign out|log ?out)\b", r"\b(sign|log) ?(?:me )?out\b"),
]
CHAT = re.compile(r"claude|chatgpt|openai|gemini|copilot|perplexity|deepseek|grok|linkedin|reddit|facebook|twitter|\bx\b|whatsapp|messenger|telegram|discord|slack|teams|outlook|gmail|mail|inbox|instagram|signal|messages", re.I)
CHATBOX = re.compile(r"\b(message|reply|comment|chat|compose|post|tweet|write to)\b", re.I)
YES = re.compile(r"\b(yes|yeah|yep|yup|sure|do it|go ahead|go for it|okay do|confirm|absolutely|please do|of course)\b")
NO = re.compile(r"\b(no|nope|don'?t|stop|cancel|never ?mind|wait)\b")


def needs_yes(button: str, goal: str, kind: str = "") -> bool:
    if len(button.split()) > 7 and (kind in ("link", "listitem", "text", "item", "row", "treeitem") or len(button.split()) > 9 and not any(re.search(p, " ".join(button.split()[:3]), re.I) for p in (MONEY.pattern, WIPE.pattern, *(r for r, _ in SAID)))):
        return False                              # a headline or a whole row that happens to say "pay faster" or "subscribe": opening it costs nothing. Real buttons have few words
    if MONEY.search(button) or WIPE.search(button):
        return True
    for risky, said in SAID:
        if re.search(risky, button, re.I):
            return not re.search(said, goal, re.I)
    return False


def enter_sends(window: str, box: str) -> bool:
    """Would Enter send something to somebody here? Only then it matters."""
    if re.search(r"search|address|find", box, re.I):
        return False
    if not box and (CHAT.search(window) or re.search(r"\b(?:chrome|chromium|edge|firefox|brave|opera|vivaldi)\W*$|\bzoom\b|\bskype\b", window, re.I)):
        return True                               # typed "somewhere": it could be anyone's message box
    return bool(CHATBOX.search(box) or CHAT.search(window) and not re.search(r"search", window, re.I))


def said_send(goal: str) -> bool:
    return bool(re.search(SAID[0][1], goal, re.I))


def enter_needs_yes(window: str, box: str, goal: str) -> bool:
    """Enter only matters where it would send a message to somebody."""
    return enter_sends(window, box) and not said_send(goal)


def answer(text: str):
    """True = yes, False = no, None = something else."""
    t = text.lower()
    if len(t.split()) > 6:
        return None
    if NO.search(t):
        return False
    return True if YES.search(t) else None
