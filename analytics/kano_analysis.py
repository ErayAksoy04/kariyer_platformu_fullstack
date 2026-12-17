"""
Kano Modeli (CS+ / CS-) ve Ödeme Eğilimi (WTP) Veri Analizi Modülü
Sunumdaki N=18 pilot saha anketi ve final raporu için hedeflenen N=100+ veri seti analizi için.
"""

from pathlib import Path
import pandas as pd


KANO_MATRIX = {
    (5, 1): "O", (5, 2): "A", (5, 3): "A", (5, 4): "A", (5, 5): "Q",
    (4, 1): "M", (4, 2): "I", (4, 3): "I", (4, 4): "I", (4, 5): "R",
    (3, 1): "M", (3, 2): "I", (3, 3): "I", (3, 4): "I", (3, 5): "R",
    (2, 1): "M", (2, 2): "I", (2, 3): "I", (2, 4): "I", (2, 5): "R",
    (1, 1): "Q", (1, 2): "R", (1, 3): "R", (1, 4): "R", (1, 5): "R",
}


def classify_kano(functional: int, dysfunctional: int) -> str:
    return KANO_MATRIX.get((int(functional), int(dysfunctional)), "I")


def analyze_kano_survey(csv_path: Path) -> pd.DataFrame:
    df = pd.read_csv(csv_path)
    results = []
    for feature, grp in df.groupby("feature"):
        cats = [classify_kano(f, d) for f, d in zip(grp["functional_score"], grp["dysfunctional_score"])]
        counts = {k: cats.count(k) for k in ["A", "O", "M", "I", "R", "Q"]}
        denom = counts["A"] + counts["O"] + counts["M"] + counts["I"]
        cs_plus = round((counts["A"] + counts["O"]) / denom, 2) if denom else 0.0
        cs_minus = round(-1 * (counts["O"] + counts["M"]) / denom, 2) if denom else 0.0
        results.append(
            {
                "feature": feature,
                "n": len(grp),
                "A": counts["A"],
                "O": counts["O"],
                "M": counts["M"],
                "I": counts["I"],
                "CS_plus": cs_plus,
                "CS_minus": cs_minus,
            }
        )
    out = pd.DataFrame(results).sort_values("CS_plus", ascending=False).reset_index(drop=True)
    return out


if __name__ == "__main__":
    sample_path = Path(__file__).parent / "pilot_survey_sample.csv"
    summary = analyze_kano_survey(sample_path)
    print("=== Kano Modeli CS+ / CS- Analiz Özeti ===")
    print(summary.to_string(index=False))
