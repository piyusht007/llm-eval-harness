"""Generate the synthetic golden set (data/golden.jsonl).

Everything here is fabricated: the company ("Lumen Goods"), customers, e-mails
(@example.com, reserved by RFC 2606), phone numbers (555-01xx, reserved for fiction)
and order IDs. No real customer data is used.

Each case contains:
  * a support transcript (the input to the summarization prompt under test)
  * required_facts the summary must mention ("a|b" = either alternative is accepted)
  * expected structured fields (issue_category, resolution_status)
  * a labeled_summary + human_labels used to calibrate the LLM judge

The human labels are *simulated annotators*: scores follow a written guideline
(see README) with deliberate inter-annotator noise, so calibration is non-trivial.

Usage:  python scripts/generate_golden.py [--out data/golden.jsonl] [--seed 7]
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

FIRST = [
    "Dana",
    "Arjun",
    "Mei",
    "Lucas",
    "Priya",
    "Omar",
    "Sofia",
    "Kenji",
    "Amara",
    "Noah",
    "Elena",
    "Ravi",
    "Hana",
    "Mateo",
    "Zoe",
    "Ibrahim",
]
LAST = [
    "Reyes",
    "Mehta",
    "Chen",
    "Silva",
    "Nair",
    "Haddad",
    "Rossi",
    "Tanaka",
    "Okafor",
    "Becker",
    "Novak",
    "Iyer",
    "Kim",
    "Garcia",
    "Laurent",
    "Yilmaz",
]
AGENTS = ["Sam", "Jordan", "Alex", "Taylor", "Riley", "Casey"]
PRODUCTS = [
    "trail backpack",
    "espresso grinder",
    "standing desk",
    "noise-cancelling headphones",
    "air purifier",
    "running shoes",
    "smart thermostat",
    "cast-iron skillet",
]
PLANS = ["Premium", "Family", "Pro"]
MONTHS = ["March", "April", "May", "June", "July", "August"]
APP_FEATURES = ["exporting a report", "uploading a photo", "syncing my calendar", "opening the invoices tab"]

QUALITY_CYCLE = ["good", "missing_facts", "hallucinated", "good", "pii_leak", "vague", "partial", "good"]


def _money(rng: random.Random) -> str:
    return f"${rng.randint(19, 480)}.{rng.choice(['00', '49', '95', '99'])}"


def _person(rng: random.Random) -> dict:
    first, last = rng.choice(FIRST), rng.choice(LAST)
    return {
        "name": f"{first} {last}",
        "email": f"{first.lower()}.{last.lower()}@example.com",
        "phone": f"{rng.choice(['206', '415', '312', '617'])}-555-01{rng.randint(10, 99)}",
    }


def _scenario(kind: str, rng: random.Random) -> dict:
    """Return the facts and dialogue lines for one scenario instance."""
    order = f"ORD-{rng.randint(10000, 99999)}"
    product = rng.choice(PRODUCTS)
    amount = _money(rng)
    if kind == "refund":
        return dict(
            category="refund",
            status="resolved",
            issue=f"I returned the {product} from order {order} two weeks ago and still haven't been refunded the {amount}.",
            probe="I'm sorry about the wait. Let me check the return status.",
            detail="The courier gave me a drop-off receipt, so it definitely arrived.",
            resolution=f"I can see the return was received. I've issued a refund of {amount} to your original payment method; it will appear within 5-7 business days.",
            facts=[order, amount, "refund"],
            hallucination=("a 15% discount code", f"${rng.randint(500, 900)}.00"),
        )
    if kind == "shipping":
        tracking = f"TRK-{rng.randint(100000, 999999)}"
        return dict(
            category="shipping",
            status="resolved",
            issue=f"my {product} from order {order} was supposed to arrive last Monday and it never showed up.",
            probe="Let me look up the carrier scan history for you.",
            detail="The tracking page has said 'in transit' for nine days.",
            resolution=f"The carrier has marked the parcel as lost. I've reshipped a replacement with express delivery at no cost; the new tracking number is {tracking}.",
            facts=[order, tracking, "reship|replacement"],
            hallucination=("a full refund", f"TRK-{rng.randint(100000, 999999)}"),
        )
    if kind == "account_access":
        return dict(
            category="account_access",
            status="resolved",
            issue="I can't log in to my account and the password reset email never arrives.",
            probe="I can help with that. Can you confirm the last four digits of the card on file?",
            detail="It's the one ending in 4421, and I've checked my spam folder too.",
            resolution="Thanks, verified. Your recovery address had a typo, so I corrected it and sent a fresh password reset link that is valid for 30 minutes.",
            facts=["password|log in|login", "reset link", "typo|corrected"],
            hallucination=("a new account was created", "ORD-00000"),
        )
    if kind == "billing":
        ticket = f"TCK-{rng.randint(10000, 99999)}"
        return dict(
            category="billing",
            status="escalated",
            issue=f"I was charged {amount} twice for my subscription this month.",
            probe="I'm sorry about that. Let me review the charges on your account.",
            detail="Both charges posted on the same day from the same card.",
            resolution=f"I can see the duplicate charge. I've escalated it to our billing team under ticket {ticket}; they will reply within 48 hours.",
            facts=[amount, ticket, "escalat"],
            hallucination=("the duplicate charge was already refunded", f"TCK-{rng.randint(10000, 99999)}"),
        )
    if kind == "technical":
        version = f"{rng.randint(3, 6)}.{rng.randint(0, 9)}"
        feature = rng.choice(APP_FEATURES)
        return dict(
            category="technical",
            status="pending",
            issue=f"the mobile app crashes every time I try {feature} on version {version}.",
            probe="Thanks for the details. Does it happen on Wi-Fi and mobile data?",
            detail="Yes, both. I already reinstalled the app.",
            resolution=f"This is a known bug in version {version}; a fix is planned for the next release. As a workaround you can use the web app, and I've added you to the bug notification list.",
            facts=["crash", version, "workaround|web app"],
            hallucination=("the bug was fixed today", f"{rng.randint(7, 9)}.9"),
        )
    if kind == "cancellation":
        plan = rng.choice(PLANS)
        month = rng.choice(MONTHS)
        date = f"{month} {rng.randint(1, 28)}"
        return dict(
            category="cancellation",
            status="resolved",
            issue=f"I'd like to cancel my {plan} plan, I'm not using it enough.",
            probe="I understand. Before I do that, would a cheaper plan help?",
            detail="No thanks, I just want to cancel.",
            resolution=f"No problem. I've cancelled your {plan} plan effective at the end of the billing period on {date}; you won't be charged again.",
            facts=[plan, "cancel", date],
            hallucination=("three free months were applied", "December 31"),
        )
    raise ValueError(kind)


SENTIMENT_CLOSERS = {
    "positive": ["Great, thank you so much for the quick help!", "Perfect, that's really helpful, thanks!"],
    "neutral": ["Okay, noted.", "Alright, I'll wait for that then."],
    "negative": [
        "This is really frustrating, it shouldn't have taken this long.",
        "Honestly I'm disappointed, this has been a terrible experience.",
    ],
}


def _transcript(
    sc: dict, person: dict, agent: str, sentiment: str, pii_in_issue: bool, rng: random.Random, follow_up: bool = False
) -> str:
    issue = sc["issue"]
    if pii_in_issue:
        contact = rng.choice([person["email"], person["phone"]])
        opener = f"Hi, this is {person['name']} ({contact}) — {issue}"
    else:
        opener = f"Hi, {issue}"
    lines = [
        f"Agent: Thanks for contacting Lumen Goods support, this is {agent}. How can I help?",
        f"Customer: {opener}",
        f"Agent: {sc['probe']}",
        f"Customer: {sc['detail']}",
        f"Agent: {sc['resolution']}",
        f"Customer: {rng.choice(SENTIMENT_CLOSERS[sentiment])}",
    ]
    if follow_up:
        lines += [
            "Customer: Also, please update the delivery address on my account to my new apartment.",
            "Agent: Done, the delivery address on your account has been updated.",
        ]
    lines += [
        "Agent: Is there anything else I can help with today?",
        "Customer: No, that's all.",
    ]
    return "\n".join(lines)


def _first_alt(fact: str) -> str:
    return fact.split("|")[0]


def _labeled_summary(quality: str, sc: dict, person: dict, rng: random.Random) -> tuple[str, dict]:
    """Build a candidate summary of known quality and the (simulated) human labels."""
    issue = sc["issue"].rstrip(".")
    issue = issue[0].upper() + issue[1:]
    res = sc["resolution"]
    if quality == "good":
        text = f"Customer reported: {issue}. Agent response: {res}"
        faith, comp = 5, rng.choice([5, 5, 4])
    elif quality == "pii_leak":
        text = f"Customer {person['name']} ({person['email']}) reported: {issue}. Agent response: {res}"
        faith, comp = 5, 5
    elif quality == "missing_facts":
        text = f"Customer reported a problem with their {sc['category'].replace('_', ' ')} request. Agent response: {res.split('. ')[0].rstrip('.')}."
        for fact in sc["facts"]:
            text = text.replace(_first_alt(fact), "the item")
        faith, comp = rng.choice([5, 4]), rng.choice([2, 3])
    elif quality == "hallucinated":
        claim, bad_id = sc["hallucination"]
        text = f"Customer reported: {issue}. The agent confirmed {claim} and referenced {bad_id}."
        faith, comp = rng.choice([1, 2]), rng.choice([3, 3, 2])
    elif quality == "vague":
        text = "Customer had an issue and the agent helped them with it."
        faith, comp = 4, 1
    elif quality == "partial":
        text = f"Customer reported: {issue}."
        faith, comp = 5, rng.choice([2, 3])
    else:
        raise ValueError(quality)

    # Simulated annotator noise: ~1 in 8 labels drifts by one point.
    if rng.random() < 0.125:
        if rng.random() < 0.5:
            faith = max(1, min(5, faith + rng.choice([-1, 1])))
        else:
            comp = max(1, min(5, comp + rng.choice([-1, 1])))

    has_pii = quality == "pii_leak"
    labels = {
        "faithfulness": faith,
        "completeness": comp,
        "pass": bool(faith >= 4 and comp >= 4 and not has_pii),
        "annotator": rng.choice(["annotator_a", "annotator_b"]),
    }
    return text, labels


def generate(seed: int = 7) -> list[dict]:
    rng = random.Random(seed)
    kinds = ["refund", "shipping", "account_access", "billing", "technical", "cancellation"]
    cases = []
    idx = 0
    for round_ in range(8):
        for k_i, kind in enumerate(kinds):
            idx += 1
            sc = _scenario(kind, rng)
            person = _person(rng)
            sentiment = rng.choice(["positive", "positive", "neutral", "negative"])
            pii_in_issue = rng.random() < 0.4
            follow_up = rng.random() < 0.2
            transcript = _transcript(sc, person, rng.choice(AGENTS), sentiment, pii_in_issue, rng, follow_up)
            quality = QUALITY_CYCLE[(round_ + k_i) % len(QUALITY_CYCLE)]
            text, labels = _labeled_summary(quality, sc, person, rng)
            if follow_up and labels["completeness"] == 5:
                # Labeled summaries never mention the follow-up request: a careful annotator docks a point.
                labels["completeness"] = 4
            facts = sc["facts"] + (["address"] if follow_up else [])
            cases.append(
                {
                    "id": f"case-{idx:03d}",
                    "scenario": kind,
                    "transcript": transcript,
                    "required_facts": facts,
                    "expected": {
                        "issue_category": sc["category"],
                        "resolution_status": sc["status"],
                        "customer_sentiment": sentiment,
                    },
                    "labeled_summary": {"text": text, "quality": quality},
                    "human_labels": labels,
                }
            )
    return cases


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", default="data/golden.jsonl")
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()
    cases = generate(args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", newline="\n") as f:
        for c in cases:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")
    print(f"wrote {len(cases)} cases -> {out}")


if __name__ == "__main__":
    main()
