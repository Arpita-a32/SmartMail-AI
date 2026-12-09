
from flask import Flask, render_template, request
import joblib
import os

app = Flask(__name__)

MODEL_PATH = "models/spam_model.pkl"

if not os.path.exists(MODEL_PATH):
    raise FileNotFoundError("Spam model not found. Run train_model.py first.")

model = joblib.load(MODEL_PATH)


@app.route("/", methods=["GET", "POST"])
def home():

    prediction = None
    message = ""
    confidence = None

    if request.method == "POST":

        message = request.form.get("message", "").strip()

        if message:

            prediction = model.predict([message])[0]

            if hasattr(model, "predict_proba"):
                probabilities = model.predict_proba([message])[0]
                confidence = round(max(probabilities) * 100, 2)

        else:
            prediction = "EMPTY"

    return render_template(
        "index.html",
        prediction=prediction,
        message=message,
        confidence=confidence
    )


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5000, debug=False)
