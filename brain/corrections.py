"""When you say "no, that's still the third video", that isn't small talk: it's the most useful thing you can say.

  complaint(text)       -> are you unhappy with what Featherfall just did?
  said_again(text)      -> "I said open notepad" -> "open notepad": you're repeating the request
  goal(last, did, text) -> the new job: what you wanted + what went wrong + what you say now
"""
import re

UH = r"(?:(?:uh|um|no|nah|hey|okay|ok|well|but|so|yeah|and|look|wait|featherfall|feather fall|sorry|actually)[ ,]+)*"
DONE = r"(?:done|do|did|finish|finished|complete|completed|open|opened|play|played|click|clicked|type|typed|write|written|wrote|save|saved|close|closed|move|moved|make|made|show|listen|change|changed|work|get|got|put|follow|erase|erased|delete|deleted|remove|removed)"
COMPLAINT = re.compile(
    rf"^{UH}(?:"
    rf"you (?:did not|didn'?t|have not|haven'?t|did ?nt|never) (?:even |really |actually |fully |quite )?{DONE}\b|"
    r"you (?:were not|weren'?t|was not|are not|aren'?t) (?:successful|right|correct|doing|able)|"
    r"you (?:failed|fell|fill|feel) (?:on |in |at )?(?:this|that|the|it|both|all|these|those|my)\b|"
    r"you (?:only|just|literally|still|again|kept|keep|messed|ruined|forgot|skipped|missed) \w+|"
    r"i (?:said|asked|meant|told you|wanted|didn'?t (?:mean|ask|say|want)) .{6,}|"
    r"(?:that|this|it)(?:'s| is| was) (?:the |only the )?(?:first|second|third|fourth|fifth|sixth) (?:one|video|result|song)|"
    r"you (?:opened|clicked|played|typed|wrote|closed|moved|picked|chose|selected|saved|deleted|made|got|put) (?:the |a |it |that |this |on |in )*(?:wrong|first|second|third|fourth|fifth|other|same|different)\b|"
    r"(?:you |you're you )*(?:opened|clicked|played|typed|wrote|closed|moved|picked|chose|selected|saved|deleted|made|did|messed) .*\b(?:instead(?: of)?|and not|but (?:not|it|i)|rather than|should have)\b|"
    r"(?:that|this|it)(?:'s| is| was) (?:still |just )?(?:not |the wrong|wrong|incorrect|the (?:first|second|third|fourth|fifth|same|other)\b)|"
    r"(?:that|it|this) (?:did not|didn'?t|does not|doesn'?t) (?:quite |really |even )?(?:work|happen|open|play|save|do)|"
    r"(?:not|wrong) (?:that|this|the|what|like|one|video|window|app|tab|file|button)\b|"
    r"(?:nothing (?:happened|changed|opened)|try again properly|still (?:not|wrong|nothing))"
    r")", re.I)
FINE = re.compile(r"\b(?:good|great|perfect|nice|thanks|thank you|spot on|well done|awesome|amazing|never ?mind|forget it|it'?s (?:fine|okay|ok))\b", re.I)
AGAIN = re.compile(rf"^{UH}(?:what )?(?:i (?:said|meant|asked(?: you)?(?: to)?|told you(?: to)?|wanted(?: you)?(?: to)?)|i'?m (?:saying|asking(?: you)?(?: to)?))[ ,]+(?:was |is |that |to |like |uh |um )*(.{{4,}})$", re.I)


def complaint(text: str) -> bool:
    return bool(COMPLAINT.match(text.strip())) and not FINE.search(text)


def said_again(text: str) -> str:
    m = AGAIN.match(text.strip())
    return m[1].strip() if m else ""


def goal(last: str, did: str, text: str) -> str:
    return (f'{last}\n(You already tried this and it went WRONG. What you did: {did[:300] or "unknown"}. The user now says: "{text}". '
            "Work out what they really wanted, look at the screen as it is now, undo or go back if needed, and do it right this time.)")
