"""The rating code, with small stand-ins for the models so the tests run in seconds without a download."""
import pytest
from lowerated.rate import utils
from lowerated.rate.entity import Entity
from lowerated.rate.reviews_extraction import read_reviews

PARTS = utils.label_columns
GOOD, BAD = "the story is great and it moves well.", "the story is awful and it drags on."


def classifier(text, labels, hypothesis_template=None):
    """Answers like transformers' zero-shot pipeline: the most likely label first."""
    good = 0.9 if "great" in text else 0.1
    score = {l: good if "good" in l else 1 - good for l in labels}
    order = sorted(labels, key=score.get, reverse=True)
    return {"labels": order, "scores": [score[l] for l in order]}


@pytest.fixture(autouse=True)
def models(monkeypatch):
    monkeypatch.setattr(utils, "load_sentiment_classifier", lambda: classifier)
    monkeypatch.setattr(utils, "load_aspect_model", lambda: (None, None))
    monkeypatch.setattr(utils, "sent_tokenize", lambda t: [s.strip() + "." for s in t.split(".") if s.strip()])
    monkeypatch.setattr(utils, "predict_snippet",
                        lambda s, aspect, model, tokenizer: [aspect.lower()] if aspect.lower() in s else [])


def test_a_bad_review_scores_low():
    # up to 0.3.4 this came out above 5, because the larger score was always read as the positive one
    assert utils.get_sentiment_score(BAD, "Story") == pytest.approx(1)
    assert utils.get_sentiment_score(GOOD, "Story") == pytest.approx(9)


def test_good_and_bad_films_come_apart():
    film = Entity("Movie", engine="classic")
    assert film.rate(reviews=[BAD])["LM6"] < 5 < film.rate(reviews=[GOOD])["LM6"]


def test_every_review_counts_once():
    long_bad = " ".join([BAD] * 9)
    assert Entity("Movie", engine="classic").rate(reviews=[long_bad, GOOD])["Story"] == pytest.approx(5)


def test_a_part_nobody_mentions_is_left_out():
    rating = Entity("Movie", engine="classic").rate(reviews=[GOOD])
    assert rating["Cinematography"] == 0 and rating["LM6"] == pytest.approx(rating["Story"])


def test_update_keeps_the_old_rating_and_moves_towards_the_new_review():
    old = Entity("Movie", engine="classic").rate(reviews=[GOOD])
    new = Entity("Movie", engine="classic").update_rating(new_review=BAD, current_ratings=old, count=1)
    assert new["Story"] == pytest.approx(5) and old["Story"] == pytest.approx(9)


def test_an_entity_of_your_own():
    assert Entity("Book", attributes=["Story"]).rate(reviews=[GOOD])["LM6"] == pytest.approx(9)


def test_short_snippets_are_joined_with_a_space():
    assert utils.merge_small_snippets(["the", "story", "is a very good one indeed", "and then some more words"]) == [
        "the story is a very good one indeed", "and then some more words"]


def test_reviews_are_read_from_a_file(tmp_path):
    f = tmp_path / "reviews.txt"
    f.write_text("Great film.\n\nAwful film.\n", encoding="utf-8")
    assert read_reviews(file_path=str(f)) == ["Great film.", "Awful film."]


def test_reviews_are_read_from_a_named_column(tmp_path):
    f = tmp_path / "reviews.csv"
    f.write_text("critic,text\nA,Great film.\nB,Awful film.\n", encoding="utf-8")
    assert read_reviews(file_path=str(f), review_column="text") == ["Great film.", "Awful film."]
