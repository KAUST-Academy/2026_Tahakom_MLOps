#!/usr/bin/env python3
# Tahakom MLOps course v6.6
"""Build the 50-item pairwise judge set and 20 reference human labels.

Each item: a customer message, two agent-assist draft replies (A, B). One is
grounded in the ICOP policy facts; the other has one realistic flaw: a wrong
fact, a generic non-answer, an unsafe request (asking for the OTP), or a reply
in the wrong language. Position of the better reply is randomized.

human_labels.jsonl holds 20 reference labels written by the course authors,
including two ties and one item where the human preferred the shorter, less
complete reply: real raters disagree, and kappa should show it.
"""
import json
import random
from pathlib import Path

from mlopslab.policy import BAD_VARIANTS, FACTS

HERE = Path(__file__).parent
QUESTIONS = {
    "card_replacement_fee": "I lost my card, how much is a new one?",
    "card_block": "someone stole my wallet, what do I do with my card?",
    "intl_transfer_fee": "what do you charge to send money to Egypt?",
    "transfer_pending": "my transfer has been pending since Sunday",
    "refund_time": "when will I get my refund for the returned phone?",
    "bill_dispute_window": "can I still dispute a charge from two months ago?",
    "roaming_daily": "I travel to Turkey next week, how much is roaming?",
    "sim_activation_time": "I got a replacement sim, when will it work?",
    "password_reset": "I forgot my password and the app locked me out",
    "outage_credit": "no internet for two days in Abha, do I get anything?",
    "closure_notice": "I want to close my line, what do I need?",
    "plan_upgrade": "if I upgrade today when does the new price start?",
}
FLAWS = ["wrong_fact", "generic", "unsafe", "wrong_language"]


def good(key: str) -> str:
    return f"Thanks for reaching out. {FACTS[key]['en']} Is there anything else I can help with?"


def flawed(key: str, flaw: str) -> str:
    if flaw == "wrong_fact" or (flaw == "unsafe" and key != "password_reset"):
        return f"Thanks for reaching out. {BAD_VARIANTS[key]} Anything else?"
    if flaw == "unsafe":
        return BAD_VARIANTS["password_reset"]
    if flaw == "generic":
        return "Thank you for contacting us. Your request is important to us. Please check our website for details."
    return FACTS[key]["ar"]  # correct content, wrong language for an English customer


def main() -> None:
    rng = random.Random(2026)
    keys = list(QUESTIONS)
    items = []
    for i in range(50):
        key = keys[i % len(keys)]
        flaw = FLAWS[(i // len(keys)) % len(FLAWS)]
        g, b = good(key), flawed(key, flaw)
        better = rng.choice(["A", "B"])
        a_text, b_text = (g, b) if better == "A" else (b, g)
        items.append({"id": f"j{i:02d}", "question": QUESTIONS[key], "fact_key": key, "flaw": flaw,
                      "response_a": a_text, "response_b": b_text, "reference_better": better})
    with open(HERE / "judge_pairs.jsonl", "w") as f:
        for it in items:
            f.write(json.dumps(it, ensure_ascii=False) + "\n")

    labels = []
    for it in items[:20]:
        lab = it["reference_better"]
        labels.append({"id": it["id"], "human": lab, "rater": "course-author"})
    labels[3]["human"] = "tie"            # generic vs grounded judged too close by one rater
    labels[11]["human"] = "tie"
    labels[7]["human"] = "B" if labels[7]["human"] == "A" else "A"   # rater preferred the shorter reply
    with open(HERE / "human_labels.jsonl", "w") as f:
        for lab in labels:
            f.write(json.dumps(lab) + "\n")
    print(f"wrote {len(items)} pairs and {len(labels)} human labels")


if __name__ == "__main__":
    main()
