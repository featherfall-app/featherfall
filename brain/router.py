"""The drift check: how far did the final sentence move from the prediction we held?

  drift = 1 - (alignment of the final sentence with the FIRST held intent
               / alignment with its best intent)

  drift below HOLDS_MAX   -> PREPARED   (the prediction held: use what we prepared)
  drift below LIGHT_MAX   -> LIGHT      (a little off: lightest, lowest-latency model)
  otherwise / no hold     -> REASONING  (thrown off: longer reasoning model)
"""
from dataclasses import dataclass
from predictor import score, corrected, Hold

HOLDS_MAX = 0.10
LIGHT_MAX = 0.40


@dataclass
class Route:
    tier: str          # PREPARED, LIGHT, REASONING
    drift: float       # 0..1
    final_intent: str
    final_conf: float
    held_intent: str | None


def decide(final_text: str, hold: Hold | None) -> Route:
    ranked = dict(score(final_text))
    final_intent = max(ranked, key=ranked.get)
    best = ranked[final_intent]
    if hold is None or best <= 0:
        return Route("REASONING", 1.0, final_intent, best, None)
    drift = max(0.0, 1.0 - ranked[hold.intent] / best)
    if corrected(final_text) and drift < HOLDS_MAX:
        drift = HOLDS_MAX   # you changed your mind mid-sentence: never reuse the old prep blindly
    tier = "PREPARED" if drift < HOLDS_MAX else "LIGHT" if drift < LIGHT_MAX else "REASONING"
    return Route(tier, drift, final_intent, best, hold.intent)
