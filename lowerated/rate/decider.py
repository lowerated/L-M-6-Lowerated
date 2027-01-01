"""Rate reviews with a decision model that runs on your own computer.

The model is Strands Decider v2 (E2B), made by the Strands Agents team at AWS and released under the
Apache 2.0 licence. It doesn't write text. It reads a review once and answers the questions below with a
probability for every possible answer. LM6 turns those probabilities into a rating from 0 to 10.

    pip install "lowerated[decider]"        (Python 3.11 or newer)

The model is downloaded the first time it is needed (about 10 GB) and then stays on your computer.
No review leaves it.
"""
import re
from functools import lru_cache
from importlib.util import find_spec
from typing import Dict, List, Optional

from lowerated.rate.utils import device, rolling_mean_update

MODEL = 'StrandsAgents/strands-decider-E2B-gemma4-v2-2611'
LONGEST_REVIEW = 30000  # characters

_NOTE = " Judge the critic's opinion, not how dark or sad the story is."

TEN_LEVELS = [
    "The critic hates the film and finds nothing of value in it",
    "The critic strongly dislikes the film",
    "The critic dislikes the film, with one or two small things in its favour",
    "The critic is mostly negative: more wrong than right",
    "The critic is mixed, leaning negative",
    "The critic is mixed, leaning positive",
    "The critic likes the film but names clear faults",
    "The critic likes the film a lot, with small complaints",
    "The critic loves the film and recommends it warmly",
    "The critic calls the film a masterpiece or one of the best of its kind",
]
FIVE_STARS = ["One star: very bad", "Two stars: poor", "Three stars: decent, mixed",
              "Four stars: very good", "Five stars: outstanding"]
PART_LEVELS = ["Very bad", "Weak", "Fine, or mixed", "Very good", "Outstanding"]
PARTS = {
    'Cinematography': 'the cinematography and camera work',
    'Direction': 'the direction',
    'Story': 'the story and script',
    'Characters': 'the characters and performances',
    'Production Design': 'the sets, costumes, effects and overall look',
    'Unique Concept': 'the originality of the idea',
    'Emotions': 'the emotional effect on the viewer',
}

# From the model's answers to the critics' own scale of 0 to 10. Fitted on 330 full reviews whose critics gave
# stars, and checked once on 303 others: see docs/rate/evaluation.md.
OVERALL = (2.4238, 0.0894, 1.4454)   # start, per level of ten, per level of five
PART = (2.1797, 1.8262)              # start, per level of five


def build_questions(attributes: List[str]) -> Dict[str, dict]:
    """Every question asked about one review. They share one reading of it, so extra ones cost little."""
    questions = {
        'ten': dict(type='score', criteria=TEN_LEVELS,
                    instructions='How much does the critic who wrote this review like the film overall?' + _NOTE),
        'five': dict(type='score', criteria=FIVE_STARS,
                     instructions='How many stars out of five would this critic give the film?' + _NOTE),
    }
    for attribute in attributes:
        part = PARTS.get(attribute, f'the {attribute.lower()}')
        questions[f'has {attribute}'] = dict(type='noul', instructions=f'The review gives an opinion on {part} of the film.')
        questions[f'how {attribute}'] = dict(type='score', criteria=PART_LEVELS,
                                             instructions=f'How good does the critic think {part} of the film is?')
    return questions


def hide_title(review: str, title: Optional[str]) -> str:
    """Replace the film's title, so that a name such as "Misery" isn't read as an opinion."""
    words = (title or '').split()
    if len(title or '') < 4:
        return review
    return re.sub(r'(?i)\b' + r'[\W_]+'.join(map(re.escape, words)) + r'\b', 'the film', review)


@lru_cache(maxsize=1)
def load_engine():
    """The model, loaded once."""
    try:
        from strands_decider.decision import load_decision_engine
    except ImportError as error:
        raise ImportError('The decision model needs Python 3.11 or newer and: pip install "lowerated[decider]"') from error
    return load_decision_engine(MODEL, device=device, dtype=None if device == 'cpu' else 'bfloat16', max_batch=8)


def is_installed() -> bool:
    """Whether the model's own library is here."""
    return find_spec('strands_decider') is not None


def ask(review: str, questions: Dict[str, dict]) -> Dict[str, float]:
    """The model's answers: the expected level for a scale, the probability of yes for a yes-or-no question."""
    from strands_decider.core import Request
    response = load_engine().evaluate(Request.model_validate(dict(model='lm6', state=review, questions=questions)))
    return {name: float(a.noul if a.type == 'noul' else a.score) for name, a in response.answers.items()}


def _clamp(value: float) -> float:
    return max(0.0, min(10.0, value))


def rate_review(review: str, attributes: List[str], title: Optional[str] = None) -> Dict[str, Dict[str, float]]:
    """One review's overall rating, and for each part of the film its rating and how sure the model is that the
    review talks about it at all."""
    answers = ask(hide_title(review, title)[:LONGEST_REVIEW], build_questions(attributes))
    start, per_ten, per_five = OVERALL
    return {
        'overall': _clamp(start + per_ten * answers['ten'] + per_five * answers['five']),
        'parts': {a: _clamp(PART[0] + PART[1] * answers[f'how {a}']) for a in attributes},
        'mentions': {a: answers[f'has {a}'] for a in attributes},
    }


def combine(rated: List[dict], attributes: List[str]) -> Dict[str, float]:
    """Average the reviews. Each counts once for 'LM6'; for a part, a review counts as much as it talks about it."""
    ratings = {}
    for a in attributes:
        weight = sum(r['mentions'][a] for r in rated)
        ratings[a] = sum(r['parts'][a] * r['mentions'][a] for r in rated) / weight if weight >= 0.5 else 0.0
    ratings['LM6'] = sum(r['overall'] for r in rated) / len(rated)
    return ratings


def get_decider_rating(reviews: List[str], attributes: List[str], title: Optional[str] = None) -> Dict[str, float]:
    """Rate a film from its reviews with the decision model."""
    reviews = [r for r in reviews if isinstance(r, str) and r.strip()]
    if not reviews:
        return {**{a: 0.0 for a in attributes}, 'LM6': 0.0}
    return combine([rate_review(r, attributes, title) for r in reviews], attributes)


def update_decider_rating(review: str, current: Dict[str, float], count: int, attributes: List[str],
                          title: Optional[str] = None) -> Dict[str, float]:
    """Add one more review to a rating made from `count` reviews."""
    new, updated = rate_review(review, attributes, title), dict(current)
    for a in attributes:
        if new['mentions'][a] >= 0.5:
            updated[a] = rolling_mean_update(updated[a], new['parts'][a], count) if updated.get(a) else new['parts'][a]
    updated['LM6'] = rolling_mean_update(current['LM6'], new['overall'], count) if count else new['overall']
    return updated
