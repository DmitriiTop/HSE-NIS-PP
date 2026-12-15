import csv
from pathlib import Path
from pipeline import OK, load_docs, verify


def evaluate(weak=False):
    facts = load_docs()
    counts = dict(TP=0, FP=0, FN=0, TN=0)
    mistakes = []
    with Path(__file__).with_name("cases.csv").open(encoding="utf-8") as file:
        for row in csv.DictReader(file):
            expected = row["supported"] == "1"
            predicted = verify(row["claim"], facts, weak)[0] == OK
            key = ("T" if predicted == expected else "F") + ("P" if predicted else "N")
            counts[key] += 1
            if predicted != expected:
                mistakes.append((key, row["claim"]))
    return counts, mistakes


if __name__ == "__main__":
    for weak in [True, False]:
        c, errors = evaluate(weak)
        print("\n", "Слабая проверка" if weak else "Строгая проверка", c)
        tp = c["TP"]
        print(f"Precision: {tp / (tp + c['FP']):.1%}, Recall: {tp / (tp + c['FN']):.1%}")
        for key, claim in errors:
            print(key, claim)
