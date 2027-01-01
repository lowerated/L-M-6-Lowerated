import torch
from transformers import BertTokenizer, BertForTokenClassification, pipeline
import numpy as np
from nltk.tokenize import sent_tokenize
from typing import Dict, List
from tqdm import tqdm
import re
from functools import lru_cache

def _pick_device() -> str:
    """The fastest device this machine has: an NVIDIA GPU, Apple's GPU, or the CPU."""
    if torch.cuda.is_available():
        return 'cuda'
    if torch.backends.mps.is_available():
        return 'mps'
    return 'cpu'

device = _pick_device()

# The models load the first time they are needed, so importing the package stays quick.
@lru_cache(maxsize=1)
def load_aspect_model():
    """The model that finds which words of a sentence are about a part of the film."""
    name = 'Lowerated/lm6-movie-aspect-extraction-bert'
    return (BertForTokenClassification.from_pretrained(name).to(device).eval(),
            BertTokenizer.from_pretrained(name))

@lru_cache(maxsize=1)
def load_sentiment_classifier():
    """The model that says whether a sentence calls a part of the film good or bad."""
    return pipeline("zero-shot-classification", model="Lowerated/lm6-deberta-v3-topic-sentiment", device=device)

# Define the label mapping
label_columns = ['Cinematography', 'Direction', 'Story', 'Characters', 'Production Design', 'Unique Concept', 'Emotions']

def get_weights(entity: str, entity_data: Dict) -> Dict[str, float]:
    """
    Description:
        Retrieve the weights for each attribute of the given entity.

    Args:
        entity (str): The name of the entity (e.g., 'Movie').
        entity_data (Dict): A dictionary containing entity information and their respective weights.

    Return:
        Dict[str, float]: A dictionary of attribute weights for the entity.
    """
    return entity_data.get(entity, {}).get('weights', {label: 1 for label in label_columns})

def entity_weights(entity: str, attributes: List[str], entity_data: Dict) -> Dict[str, float]:
    """The weight of each attribute asked for: the entity's own where it has one, otherwise 1."""
    known = entity_data.get(entity, {}).get('weights', {})
    return {attribute: known.get(attribute, 1) for attribute in attributes}

def rolling_mean_update(current_mean: float, new_value: float, count: int) -> float:
    """
    Description:
        Update the rolling mean with a new value.

    Args:
        current_mean (float): The current mean value.
        new_value (float): The new value to incorporate into the rolling mean.
        count (int): The number of data points considered so far.

    Return:
        float: The updated rolling mean.
    """
    if abs(new_value - current_mean) == 0:
        return current_mean
    updated_mean = ((current_mean * count) + new_value) / (count + 1)
    # Ensure the updated mean does not exceed 10
    return max(0, min(10, updated_mean))


def remove_specific_characters(strings_list):
    # Define the characters to be removed
    characters_to_remove = {
    '\x8d', '\x8b', '\x8c', '\x8f', '\x87', '\x8e', '\x81',
    '\x8a', '\x83', '\x94', '\x95', '\x97', '\x91', '\x89',
    '\x80', '\x99', '\x9e', '\xad', '\x9d', '\x98', '\x93',
    '\x82', '\x9c', '\x9f'"®", "´", "¿", "¥",
        "\u00c3", "\u00a2", "\u00c2", "\u0080", "\u00c2", "\u0099"
    }

    cleaned_strings_list = []

    for string in strings_list:
        cleaned_string = ''.join(char for char in string if char not in characters_to_remove)
        cleaned_strings_list.append(cleaned_string)

    return cleaned_strings_list

def remove_double_spaces(strings):
    pattern = re.compile(r'\s{2,}')  # Regex to match two or more spaces
    return [pattern.sub(' ', text) for text in strings]

def remove_multiple_punctuation(strings):
    # Create patterns to find multiple occurrences of ., !, and ,
    patterns = {
        r'\.{2,}': '.',
        r'\!{2,}': '!',
        r'\,{2,}': ','
    }

    # Process each string in the list
    cleaned_strings = []
    for text in strings:
        for pattern, replacement in patterns.items():
            text = re.sub(pattern, replacement, text)
        cleaned_strings.append(text)

    return cleaned_strings

def clean_text(text):
    original_review= remove_double_spaces([text])
    original_review= remove_multiple_punctuation(original_review)
    original_review = remove_specific_characters(original_review)[0]
    text = original_review.lower()
    text = re.sub(r'\n+', ' ', text)  # Replace newlines with a space
    text = re.sub(r'\.\.+', '.', text)  # Replace multiple periods with a single period
    # text=text.replace(',','')
    # text=text.replace('.','')
    text = re.sub(r'\s+', ' ', text).strip()  # Replace multiple spaces with a single space
    return text

def fix_special_characters(snippet):
    snippet=snippet.replace("[UNK]",'')
    snippet=snippet.replace(" ##",'')
    snippet=snippet.replace(" '","'")
    snippet=snippet.replace(" ’","’")
    snippet=snippet.replace("’ ","’")
    snippet=snippet.replace("' ","'")
    snippet=snippet.replace(" -","-")
    snippet=snippet.replace("- ","-")
    snippet=snippet.replace("/ ","/")
    snippet=snippet.replace(" /","/")
    snippet=snippet.replace(" :",":")
    snippet=snippet.replace(": ",":")
    return snippet

def predict_snippet(review, aspect, model, tokenizer, max_len=512):
    # Tokenize the input and move tensors to the correct device
    inputs = tokenizer.encode_plus(
        review,
        aspect,
        add_special_tokens=True,
        max_length=max_len,
        padding='max_length',
        return_attention_mask=True,
        return_tensors='pt',
        truncation='longest_first'
    )

    input_ids = inputs['input_ids'].to(device)
    attention_mask = inputs['attention_mask'].to(device)

    # Make predictions
    with torch.no_grad():
        outputs = model(input_ids=input_ids, attention_mask=attention_mask)
        logits = outputs.logits

    # Move logits back to CPU for processing
    predictions = torch.argmax(logits, dim=2).flatten().cpu().tolist()
    new_predictions = predictions.copy()

    # Decode the tokens
    tokens = tokenizer.convert_ids_to_tokens(input_ids.flatten().cpu().tolist())
    snippets = []
    snippet = []
    i = 0

    # Process tokens and labels to extract relevant snippets
    for token, label in zip(tokens, predictions):
        if label == 1:
            new_predictions[i] = 1
            snippet.append(token)
        elif label == 0 and i > 0 and i + 1 < len(tokens) and predictions[i - 1] == 1 and predictions[i + 1] == 1:
            new_predictions[i] = 1
            snippet.append(token)
        elif len(snippet):
            snippets.append(' '.join(snippet))
            snippet = []
        i += 1

    # Refine predictions based on the 1,0,0,1 pattern
    for i in range(1, len(new_predictions) - 2):
        if new_predictions[i] == 0 and new_predictions[i+1] == 0 and new_predictions[i-1] == 1 and new_predictions[i+2] == 1:
            new_predictions[i] = 1
            new_predictions[i+1] = 1

    return snippets



# How each part of a film is named when the classifier is asked about it
ASPECT_WORDS = {'Emotions': 'emotional effect', 'Unique Concept': 'concept'}

def get_sentiment_score(text: str, aspect: str) -> float:
    """
    Description:
        Say how good a sentence makes one part of the film sound.

        Up to version 0.3.4 this took `scores[0]` as the positive score. The classifier sorts its
        answers with the most likely first, so `scores[0]` was the larger score whichever label won,
        and a clearly bad review came out as a good one. The score is now looked up by its label.

    Args:
        text (str): The sentence that talks about the aspect.
        aspect (str): The aspect being analyzed.

    Return:
        float: The sentiment score, from 0 (bad) to 10 (good).
    """
    word = ASPECT_WORDS.get(aspect, aspect.lower())
    good, bad = f"The {word} of the film is good.", f"The {word} of the film is bad."
    result = load_sentiment_classifier()(text, [good, bad], hypothesis_template="{}")
    return max(0.0, min(10.0, dict(zip(result['labels'], result['scores']))[good] * 10))

def compute_overall_rating(predictions: np.ndarray, weights: Dict[str, float], attributes: List[str] = None) -> float:
    """
    Description:
        Compute the overall rating for an entity by applying weights to the aspect predictions.

    Args:
        predictions (np.ndarray): Array of sentiment scores for each aspect.
        weights (Dict[str, float]): A dictionary of weights for each aspect.
        attributes (List[str], optional): The attribute each prediction belongs to, in order. Defaults to the movie attributes.

    Return:
        float: The overall weighted rating.
    """
    filtered_predictions = []
    filtered_weights = []

    for i, pred in enumerate(predictions):
        if pred != 0:
            filtered_predictions.append(pred)
            filtered_weights.append(weights[(attributes or label_columns)[i]])

    if not filtered_predictions:
        return 0.0

    weighted_sum = sum(pred * weight for pred, weight in zip(filtered_predictions, filtered_weights))
    total_weight = sum(filtered_weights)
    return max(0, min(10, weighted_sum / total_weight))  # Clamp the overall rating between 0 and 10

def merge_small_snippets(snippets: List[str], least: int = 5) -> List[str]:
    """
    Description:
        Join snippets of fewer than `least` words to the one after them.
    """
    merged, current = [], ""
    for snippet in snippets:
        if len(current.split()) < least:
            current = f"{current} {snippet}".strip()
        else:
            merged.append(current)
            current = snippet
    if current:
        merged.append(current)
    return merged

def read_review(review: str, attributes: List[str]) -> Dict[str, List[float]]:
    """
    Description:
        Find what one review says about each attribute, and score every sentence that talks about it.

        The whole sentence is scored, not only the words the aspect model picked out. Those words are
        often a fragment such as "the story", which on its own is neither good nor bad.

    Args:
        review (str): The review text.
        attributes (List[str]): The attributes to look for.

    Return:
        Dict[str, List[float]]: The scores (0 to 10) found for each attribute.
    """
    model, tokenizer = load_aspect_model()
    scores = {attribute: [] for attribute in attributes}
    for sentence in sent_tokenize(clean_text(review)):
        for aspect in attributes:
            found = merge_small_snippets(predict_snippet(sentence, aspect, model=model, tokenizer=tokenizer))
            if found:
                scores[aspect] += [get_sentiment_score(sentence, aspect)] * len(found)
    return scores

def review_ratings(scores: Dict[str, List[float]]) -> Dict[str, float]:
    """One review's rating for each attribute: the average of its scores, or 0 if it says nothing."""
    return {aspect: float(np.mean(found)) if found else 0.0 for aspect, found in scores.items()}

def average_ratings(per_review: List[Dict[str, float]], attributes: List[str], weights: Dict[str, float]) -> Dict[str, float]:
    """Average the reviews attribute by attribute, so that a long review counts as much as a short one."""
    ratings = {}
    for aspect in attributes:
        given = [r[aspect] for r in per_review if r[aspect] != 0]
        ratings[aspect] = float(np.mean(given)) if given else 0.0
    ratings['LM6'] = compute_overall_rating(np.array([ratings[a] for a in attributes]), weights, attributes)
    return ratings

def get_rating(reviews: List[str], entity: str, attributes: List[str], entity_data: Dict) -> Dict[str, float]:
    """
    Description:
        Calculate the sentiment ratings for a list of reviews and compute an overall rating.

    Args:
        reviews (List[str]): A list of review texts.
        entity (str): The name of the entity (e.g., 'Movie').
        attributes (List[str]): A list of attributes/aspects to rate.
        entity_data (Dict): A dictionary containing entity information and their respective weights.

    Return:
        Dict[str, float]: A dictionary of sentiment scores for each aspect, including the overall 'LM6' rating.
    """
    per_review = [review_ratings(read_review(review, attributes)) for review in tqdm(reviews)]
    return average_ratings(per_review, attributes, entity_weights(entity, attributes, entity_data))

def update_rating_with_new_review(review: str, current_ratings: Dict[str, float], count: int, entity: str, attributes: List[str], entity_data: Dict) -> Dict[str, float]:
    """
    Description:
        Update the current sentiment ratings with a new review. If the previous value for an aspect is zero,
        it calculates a normal mean instead of using a rolling mean.

    Args:
        review (str): The new review text.
        current_ratings (Dict[str, float]): The current ratings for each attribute.
        count (int): The number of reviews considered so far.
        entity (str): The name of the entity (e.g., 'Movie').
        attributes (List[str]): A list of attributes/aspects to rate.
        entity_data (Dict): A dictionary containing entity information and their respective weights.

    Return:
        Dict[str, float]: The updated ratings for each attribute, including the overall 'LM6' rating.
    """
    new = review_ratings(read_review(review, attributes))
    updated = dict(current_ratings)
    for aspect in attributes:
        if new[aspect] == 0:
            continue  # the review says nothing about this attribute
        if updated.get(aspect, 0) == 0:
            updated[aspect] = new[aspect]
        else:
            updated[aspect] = rolling_mean_update(updated[aspect], new[aspect], count)
    updated['LM6'] = compute_overall_rating(
        np.array([updated.get(a, 0) for a in attributes]), entity_weights(entity, attributes, entity_data), attributes)
    return updated
