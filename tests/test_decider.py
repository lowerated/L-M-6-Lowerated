"""The decision-model engine, with a stand-in for the model so nothing is downloaded."""
import pytest
from lowerated.rate import decider
from lowerated.rate.entity import Entity

seen = []


def fake_ask(review, questions):
    seen.append((review, questions))
    level = 0.9 if 'great' in review else 0.1
    top = {'ten': 9, 'five': 4}
    return {n: (1.0 if n[4:].lower() in review.lower() else 0.0) if n.startswith('has ') else level * top.get(n, 4) for n in questions}


@pytest.fixture(autouse=True)
def model(monkeypatch):
    seen.clear()
    monkeypatch.setattr(decider, 'ask', fake_ask)


def film():
    return Entity('Movie', engine='decider')


def test_good_and_bad_films_come_apart():
    good, bad = film().rate(reviews=['a great story']), film().rate(reviews=['an awful story'])
    assert bad['LM6'] < 5 < 7 < good['LM6'] <= 10


def test_every_review_counts_once():
    one, two = film().rate(reviews=['great'])['LM6'], film().rate(reviews=['awful ' * 50])['LM6']
    assert film().rate(reviews=['great', 'awful ' * 50])['LM6'] == pytest.approx((one + two) / 2)


def test_a_part_nobody_mentions_has_no_rating():
    rating = film().rate(reviews=['a great story'])
    assert rating['Story'] > 5 and rating['Cinematography'] == 0


def test_the_title_is_hidden():
    film().rate(reviews=['Misery, or MISERY: great'], title='Misery')
    assert 'misery' not in seen[0][0].lower()


def test_update_moves_towards_the_new_review():
    old = film().rate(reviews=['a great story'])
    new = film().update_rating('an awful story', old, count=1)
    assert new['LM6'] == pytest.approx(film().rate(reviews=['a great story', 'an awful story'])['LM6'])


def test_empty_reviews_are_skipped():
    assert film().rate(reviews=['', '  '])['LM6'] == 0 and not seen


def test_engine_choice(monkeypatch):
    monkeypatch.setattr(decider, 'is_installed', lambda: False)
    assert Entity('Movie').engine == 'classic'
    monkeypatch.setattr(decider, 'is_installed', lambda: True)
    assert Entity('Movie').engine == 'decider' and Entity('Car', ['Speed']).engine == 'classic'
    with pytest.raises(ValueError):
        Entity('Car', ['Speed'], engine='decider')
    with pytest.raises(ValueError):
        Entity('Movie', engine='magic')
