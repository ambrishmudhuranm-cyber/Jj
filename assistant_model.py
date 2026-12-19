from pathlib import Path

from joblib import dump, load
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline


ROOT = Path(__file__).resolve().parent
MODEL_PATH = ROOT / "assistant_intent.joblib"

TRAINING_DATA = {
    "find_talent": [
        "find a singer near me", "show dancers", "search for musicians",
        "find local talent", "look for a cricket coach", "show makers",
    ],
    "seminars": [
        "show seminars", "workshops near me", "online seminar",
        "register for a workshop", "seminar schedule", "in person workshop",
    ],
    "creator": [
        "upload my work", "creator studio", "add a photo", "upload video",
        "publish audio", "my creations",
    ],
    "booking": [
        "book a talent", "booking help", "pay for booking",
        "how to book", "UPI payment", "booking status",
    ],
    "profile": [
        "create my profile", "share my talent", "join as talent",
        "update profile", "register talent",
    ],
    "help": [
        "help", "what can you do", "how does this app work",
        "support", "assistant help",
    ],
}


def build_model():
    texts = []
    labels = []
    for intent, examples in TRAINING_DATA.items():
        texts.extend(examples)
        labels.extend([intent] * len(examples))
    model = Pipeline([
        ("tfidf", TfidfVectorizer(ngram_range=(1, 2), lowercase=True)),
        ("classifier", MultinomialNB(alpha=0.3)),
    ])
    model.fit(texts, labels)
    dump(model, MODEL_PATH)
    return model


def get_model():
    if MODEL_PATH.exists():
        try:
            return load(MODEL_PATH)
        except Exception:
            pass
    return build_model()


def classify(text):
    model = get_model()
    probabilities = model.predict_proba([text])[0]
    intent = model.classes_[probabilities.argmax()]
    confidence = float(probabilities.max())
    if confidence < 0.22:
        intent = "help"
    return intent, confidence
