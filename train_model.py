
import os
import joblib
import pandas as pd

from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import Pipeline
from sklearn.naive_bayes import MultinomialNB
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, f1_score

DATA_PATH = "data/SMSSpamCollection"

os.makedirs("models", exist_ok=True)

print("SMARTMAIL AI - MODEL TRAINING STARTED")

# Load dataset
df = pd.read_csv(
    DATA_PATH,
    sep="\t",
    header=None,
    names=["label", "message"],
    encoding="latin-1"
)

df = df.dropna()
df = df[df["label"].isin(["ham", "spam"])]

print("Dataset loaded:", len(df), "records")

X = df["message"].astype(str)
y = df["label"]

X_train, X_test, y_train, y_test = train_test_split(
    X, y,
    test_size=0.2,
    random_state=42,
    stratify=y
)

models = {
    "Naive Bayes": MultinomialNB(),
    "Logistic Regression": LogisticRegression(
        max_iter=1000,
        class_weight="balanced"
    )
}

best_model = None
best_f1 = -1

for name, classifier in models.items():

    print("\nTraining:", name)

    pipeline = Pipeline([
        ("tfidf", TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=10000
        )),
        ("classifier", classifier)
    ])

    pipeline.fit(X_train, y_train)

    predictions = pipeline.predict(X_test)

    accuracy = accuracy_score(y_test, predictions)
    f1 = f1_score(y_test, predictions, pos_label="spam")

    print("Accuracy:", round(accuracy * 100, 2), "%")
    print("Spam F1 Score:", round(f1 * 100, 2), "%")

    if f1 > best_f1:
        best_f1 = f1
        best_model = pipeline
        best_name = name

joblib.dump(best_model, "models/spam_model.pkl")

print("\nBest Model:", best_name)
print("Best F1 Score:", round(best_f1 * 100, 2), "%")
print("Model saved successfully!")
print("SMARTMAIL AI TRAINING COMPLETED")
