"""Paired synthetic routing probes for a loopback word-model service."""
import argparse
from http.client import HTTPConnection
import json
import math
from pathlib import Path
from time import perf_counter

# Each pair represents one intent. Keep development probes separate from training.
PAIRS = (
    ("ACCOUNT", "I forgot my password", "J’ai oublié mon mot de passe"),
    ("ACCOUNT", "Help me create an account", "Aidez-moi à créer un compte"),
    ("CANCEL", "Please cancel my order", "Veuillez annuler ma commande"),
    ("CANCEL", "Can I stop my purchase before it ships?", "Puis-je annuler mon achat avant son expédition ?"),
    ("CONTACT", "Connect me to a human agent", "Mettez-moi en contact avec un conseiller"),
    ("CONTACT", "How can I reach customer support?", "Comment joindre le service à la clientèle ?"),
    ("DELIVERY", "Can I change my delivery address?", "Puis-je changer mon adresse de livraison ?"),
    ("DELIVERY", "What delivery options are available?", "Quelles options de livraison proposez-vous ?"),
    ("FEEDBACK", "I want to leave feedback", "Je voudrais donner mon avis"),
    ("FEEDBACK", "How do I file a complaint?", "Comment déposer une plainte ?"),
    ("INVOICE", "Please send my invoice", "Veuillez m’envoyer ma facture"),
    ("INVOICE", "I need a copy of the bill", "Il me faut une copie de la facture"),
    ("ORDER", "How do I track my order?", "Comment suivre ma commande ?"),
    ("ORDER", "Can I add an item to my order?", "Puis-je ajouter un article à ma commande ?"),
    ("PAYMENT", "My payment was declined", "Mon paiement a été refusé"),
    ("PAYMENT", "Which payment methods do you accept?", "Quels modes de paiement acceptez-vous ?"),
    ("REFUND", "Where is my refund?", "Où en est mon remboursement ?"),
    ("REFUND", "I want my money back", "Je voudrais être remboursé"),
    ("SHIPPING", "What are your shipping fees?", "Quels sont vos frais d’expédition ?"),
    ("SHIPPING", "Do you ship internationally?", "Expédiez-vous à l’étranger ?"),
    ("SUBSCRIPTION", "Please cancel my subscription", "Veuillez résilier mon abonnement"),
    ("SUBSCRIPTION", "I want to unsubscribe from your newsletter", "Je veux me désabonner de votre infolettre"),
)


def summarize(pairs):
    labels = sorted({label for label, _ in pairs})
    correct = sum(label == guess for label, guess in pairs)
    withheld = sum(guess is None for _, guess in pairs)
    f1 = []
    for label in labels:
        hits = sum(actual == guess == label for actual, guess in pairs)
        denominator = sum(actual == label for actual, _ in pairs) + sum(
            guess == label for _, guess in pairs)
        f1.append(2 * hits / denominator)
    return {"cases": len(pairs), "correct": correct, "abstained": withheld,
            "wrong_suggestions": len(pairs) - correct - withheld,
            "coverage": 1 - withheld / len(pairs), "macro_f1": sum(f1) / len(labels)}


def paired_outcomes(english, french):
    """Preserve translation-level regressions without retaining message text."""
    totals = dict(both_correct=0, english_only=0, french_only=0, neither_correct=0)
    review = []
    for i, ((label, en), (target, fr)) in enumerate(zip(english, french, strict=True), 1):
        if label != target:
            raise ValueError("Paired requests must have the same intended category")
        key = ("both_correct" if fr == label else "english_only") if en == label else (
            "french_only" if fr == label else "neither_correct")
        totals[key] += 1
        if key != "both_correct":
            review.append(dict(pair=i, expected=label, en=en, fr=fr, outcome=key))
    return dict(counts=totals, review=review)


def benchmark(port):
    connection = HTTPConnection("127.0.0.1", port, timeout=10)

    def request(path, payload=None):
        body = json.dumps(payload).encode() if payload is not None else None
        connection.request("POST" if body else "GET", path, body, {"Content-Type": "application/json"})
        response = connection.getresponse()
        data = response.read()
        if response.status != 200:
            raise RuntimeError(f"{path} returned HTTP {response.status}")
        return json.loads(data)

    try:
        ready = request("/readyz")
        info = request("/diagnostics")
        if not info["storage_available"] or not info["human_review_required"]:
            raise RuntimeError("Workspace storage or review policy unavailable")
        fingerprint = ready["model_sha256"]

        def predict(text):
            result = request("/predict", {"text": text})
            if (result["model_sha256"] != fingerprint or result["model_mode"] != "word"
                    or result["requires_human_review"] is not True):
                raise RuntimeError("Model identity or human review contract changed")
            guess = result["suggested_category"]
            if result["decision"] != ("abstain" if guess is None else "suggestion"):
                raise RuntimeError("Inconsistent routing decision")
            return guess

        outcomes = {"en": [], "fr": []}
        for label, english, french in PAIRS:
            outcomes["en"].append((label, predict(english)))
            outcomes["fr"].append((label, predict(french)))
        # The first 44 calls warm the service. Repeats only measure latency.
        times = []
        start = perf_counter()
        for _ in range(5):
            for i, (_, english, french) in enumerate(PAIRS):
                for language, text in (("en", english), ("fr", french)):
                    before = perf_counter()
                    guess = predict(text)
                    if guess != outcomes[language][i][1]:
                        raise RuntimeError(f"Routing changed for {language} pair {i + 1}")
                    times.append(1000 * (perf_counter() - before))
        elapsed = perf_counter() - start
        times.sort()
        return {"scope": "synthetic paired development probes, word model, sequential HTTP",
                "version": info["application_version"], "model_sha256": fingerprint,
                "languages": {k: summarize(v) for k, v in outcomes.items()},
                "paired": paired_outcomes(outcomes["en"], outcomes["fr"]),
                "warmup": 2 * len(PAIRS), "timed_requests": len(times),
                "requests_per_second": len(times) / elapsed,
                "p50_ms": times[math.ceil(.50 * len(times)) - 1],
                "p95_ms": times[math.ceil(.95 * len(times)) - 1]}
    finally:
        connection.close()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.port <= 65535 or args.output.exists():
        parser.error("Choose a valid port and a new output path")
    report = json.dumps(benchmark(args.port), indent=2, allow_nan=False)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(report + "\n")
    print(report)
