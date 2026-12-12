import csv


def avg_valid_scores(path="scores.csv"):
    total = 0.0
    count = 0
    with open(path, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            count += 1
            val = row["score"].strip()
            if val:
                total += float(val)
    return total / count


if __name__ == "__main__":
    print(f"Average valid score: {avg_valid_scores():.2f}")
