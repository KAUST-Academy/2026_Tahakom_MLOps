# Tahakom MLOps course v6.4
"""Deterministic support-message fixtures (English and Arabic).

The course runs offline-first: every lab can use this synthetic dataset, which
needs no download. The cloud route can swap in banking77 with
``scripts/fetch_assets.py``; both produce the same columns:

    message_id, text, intent, lang, channel, segment, event_time

``make_split`` is fully determined by its seed, so two teams generating the
fixture get byte-identical parquet files and identical digests.
"""
from __future__ import annotations

import hashlib
import random
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd

from . import INTENTS

EN = {
    "card_lost": [
        "I lost my {card} card",
        "my {card} card was stolen yesterday",
        "please block my {card} card, I cannot find it",
        "someone took my wallet with the {card} card",
        "how do I freeze a missing {card} card",
    ],
    "balance_inquiry": [
        "what is my current balance",
        "how much money is left in my {account} account",
        "show me the balance of my {account} account",
        "check my {account} balance please",
        "can you tell me my available balance",
    ],
    "transfer_failed": [
        "my transfer of {amount} SAR failed",
        "the transfer to my brother did not go through",
        "why was my {amount} SAR transfer rejected",
        "I sent {amount} SAR but the recipient did not get it",
        "transfer stuck in pending since {day}",
    ],
    "bill_dispute": [
        "my bill for {month} is wrong",
        "I was charged {amount} SAR that I do not recognise on my bill",
        "dispute the extra charge on my {month} invoice",
        "why is my bill so high this month",
        "there is a double charge on my bill",
    ],
    "sim_activation": [
        "how do I activate my new sim",
        "my new sim card is not working",
        "activate the esim I bought {day}",
        "the sim says no service after I inserted it",
        "I need to activate a replacement sim",
    ],
    "roaming_activation": [
        "turn on roaming, I travel to {country} {day}",
        "how do I enable international roaming",
        "I am in {country} and my phone has no signal",
        "activate a roaming package for {country}",
        "does my plan include roaming in {country}",
    ],
    "password_reset": [
        "I forgot my password",
        "reset my app password please",
        "I cannot log in to the app",
        "my account is locked after wrong password attempts",
        "the otp for password reset never arrives",
    ],
    "plan_upgrade": [
        "I want to upgrade to the {plan} plan",
        "what do I get if I move to {plan}",
        "change my package to {plan}",
        "is there a bigger data plan than mine",
        "upgrade my line to unlimited data",
    ],
    "refund_request": [
        "I want a refund for {amount} SAR",
        "please return the money for the cancelled order",
        "refund the duplicate payment of {amount} SAR",
        "how long does a refund take",
        "I returned the device, where is my refund",
    ],
    "network_outage": [
        "no internet in {city} since {day}",
        "the network is down in my area",
        "calls keep dropping in {city}",
        "is there an outage in {city}",
        "very slow data speed near {city} centre",
    ],
    "account_closure": [
        "close my account",
        "I want to cancel my subscription",
        "how do I terminate my contract",
        "please delete my account and data",
        "I am leaving, close my {account} account",
    ],
    "fee_inquiry": [
        "what is the fee for an international transfer",
        "why did you charge me a {amount} SAR fee",
        "how much does it cost to replace a card",
        "are there fees for cash withdrawal abroad",
        "explain the monthly service fee",
    ],
}

AR = {
    "card_lost": [
        "فقدت بطاقة {card_ar}",
        "سرقت بطاقتي {card_ar} أمس",
        "أرجو إيقاف بطاقتي لا أجدها",
        "كيف أجمد البطاقة المفقودة",
    ],
    "balance_inquiry": [
        "كم رصيدي الحالي",
        "أريد معرفة الرصيد المتبقي في حسابي",
        "اعرض رصيد الحساب من فضلك",
        "ما هو الرصيد المتاح",
    ],
    "transfer_failed": [
        "فشلت حوالة بمبلغ {amount} ريال",
        "التحويل لم يصل إلى المستفيد",
        "لماذا تم رفض تحويل {amount} ريال",
        "الحوالة معلقة منذ {day_ar}",
    ],
    "bill_dispute": [
        "فاتورة شهر {month_ar} غير صحيحة",
        "يوجد مبلغ {amount} ريال لا أعرفه في الفاتورة",
        "أعترض على الرسوم الإضافية في فاتورتي",
        "لماذا الفاتورة مرتفعة هذا الشهر",
    ],
    "sim_activation": [
        "كيف أفعل الشريحة الجديدة",
        "الشريحة الجديدة لا تعمل",
        "أريد تفعيل الشريحة الإلكترونية",
        "الجوال يظهر لا توجد خدمة بعد تركيب الشريحة",
    ],
    "roaming_activation": [
        "فعل التجوال لأني مسافر إلى {country_ar}",
        "كيف أفعل التجوال الدولي",
        "أنا في {country_ar} ولا توجد تغطية",
        "أريد باقة تجوال إلى {country_ar}",
    ],
    "password_reset": [
        "نسيت كلمة المرور",
        "أريد إعادة تعيين كلمة مرور التطبيق",
        "لا أستطيع الدخول إلى التطبيق",
        "رمز التحقق لا يصلني",
    ],
    "plan_upgrade": [
        "أريد الترقية إلى باقة {plan}",
        "ما مزايا باقة {plan}",
        "غير باقتي إلى باقة أكبر",
        "أريد بيانات غير محدودة",
    ],
    "refund_request": [
        "أريد استرداد مبلغ {amount} ريال",
        "أرجعوا لي المبلغ المدفوع مرتين",
        "كم يستغرق الاسترداد",
        "أعدت الجهاز ولم يصلني المبلغ",
    ],
    "network_outage": [
        "لا يوجد إنترنت في {city_ar} منذ {day_ar}",
        "الشبكة مقطوعة في منطقتي",
        "المكالمات تنقطع باستمرار في {city_ar}",
        "هل يوجد عطل في الشبكة في {city_ar}",
    ],
    "account_closure": [
        "أريد إغلاق حسابي",
        "ألغ اشتراكي من فضلك",
        "كيف أنهي العقد",
        "احذفوا حسابي وبياناتي",
    ],
    "fee_inquiry": [
        "كم رسوم التحويل الدولي",
        "لماذا خصمتم رسوم {amount} ريال",
        "كم تكلفة إصدار بطاقة بديلة",
        "ما هي الرسوم الشهرية",
    ],
}

# Genuinely ambiguous messages: the label is one of several plausible intents.
# They give the fixture an irreducible error floor, so evaluation, slicing and
# quantization gates have something real to measure.
AMBIGUOUS = [
    ("there is a problem with a charge", ["bill_dispute", "fee_inquiry", "refund_request"]),
    ("you took money from me", ["bill_dispute", "fee_inquiry", "refund_request"]),
    ("my card is not working", ["card_lost", "password_reset"]),
    ("the app is not working", ["password_reset", "network_outage"]),
    ("I cannot connect", ["network_outage", "sim_activation", "roaming_activation"]),
    ("I want to change my account", ["plan_upgrade", "account_closure"]),
    ("money did not arrive", ["transfer_failed", "refund_request"]),
    ("help with my line", ["sim_activation", "plan_upgrade", "network_outage"]),
    ("مشكلة في الخصم", ["bill_dispute", "fee_inquiry", "refund_request"]),
    ("التطبيق لا يعمل", ["password_reset", "network_outage"]),
    ("لا أستطيع الاتصال", ["network_outage", "sim_activation", "roaming_activation"]),
    ("المبلغ لم يصل", ["transfer_failed", "refund_request"]),
]

SLOTS = {
    "card": ["debit", "credit", "mada", "visa", "prepaid"],
    "card_ar": ["مدى", "الائتمانية", "الخصم", "مسبقة الدفع"],
    "account": ["savings", "current", "salary", "business"],
    "amount": ["50", "120", "300", "750", "1,500", "2000", "4,250"],
    "day": ["yesterday", "this morning", "last week", "Sunday", "two days ago"],
    "day_ar": ["أمس", "الصباح", "الأسبوع الماضي", "يومين"],
    "month": ["January", "March", "June", "September", "last month"],
    "month_ar": ["يناير", "مارس", "يونيو", "سبتمبر", "الماضي"],
    "country": ["Egypt", "Turkey", "the UK", "Malaysia", "Bahrain", "France"],
    "country_ar": ["مصر", "تركيا", "بريطانيا", "ماليزيا", "البحرين"],
    "plan": ["Gold", "Platinum", "Unlimited 5G", "Family"],
    "city": ["Riyadh", "Jeddah", "Dammam", "Abha", "Tabuk", "Medina"],
    "city_ar": ["الرياض", "جدة", "الدمام", "أبها", "تبوك", "المدينة"],
}

CHANNELS = ["app", "web", "call_transcript"]
SEGMENTS = ["retail", "premium", "business"]
PREFIXES_EN = ["", "", "", "hi, ", "hello, ", "good morning, ", "urgent: ", "please help, "]
SUFFIXES_EN = ["", "", "", " thanks", " asap", "?", " please", " !!"]
PREFIXES_AR = ["", "", "السلام عليكم ", "مرحبا ", "عاجل "]
SUFFIXES_AR = ["", "", " شكرا", " بسرعة", " لو سمحت"]


@dataclass(frozen=True)
class SplitSpec:
    n: int
    arabic_share: float = 0.25
    typo_rate: float = 0.06
    label_noise: float = 0.03
    ambiguous_rate: float = 0.10
    start: datetime = datetime(2026, 1, 1, tzinfo=timezone.utc)
    days: int = 60


def _typo(text: str, rng: random.Random) -> str:
    if len(text) < 6:
        return text
    i = rng.randrange(1, len(text) - 1)
    op = rng.choice(["drop", "swap", "dup"])
    if op == "drop":
        return text[:i] + text[i + 1 :]
    if op == "swap":
        return text[: i - 1] + text[i] + text[i - 1] + text[i + 1 :]
    return text[:i] + text[i] + text[i:]


def _fill(template: str, rng: random.Random) -> str:
    out = template
    for key, values in SLOTS.items():
        token = "{" + key + "}"
        while token in out:
            out = out.replace(token, rng.choice(values), 1)
    return out


def make_split(spec: SplitSpec, seed: int, id_prefix: str) -> pd.DataFrame:
    rng = random.Random(seed)
    rows = []
    for i in range(spec.n):
        intent = INTENTS[i % len(INTENTS)] if i < len(INTENTS) * 4 else rng.choice(INTENTS)
        lang = "ar" if rng.random() < spec.arabic_share else "en"
        if rng.random() < spec.ambiguous_rate:
            pool = [a for a in AMBIGUOUS if (a[0][0] > "\u0600") == (lang == "ar")]
            text, candidates = rng.choice(pool)
            intent = rng.choice(candidates)
            text = (rng.choice(PREFIXES_AR) if lang == "ar" else rng.choice(PREFIXES_EN)) + text
        elif lang == "en":
            text = _fill(rng.choice(EN[intent]), rng)
            text = rng.choice(PREFIXES_EN) + text + rng.choice(SUFFIXES_EN)
            if rng.random() < 0.5:
                text = text.lower()
        else:
            text = rng.choice(PREFIXES_AR) + _fill(rng.choice(AR[intent]), rng) + rng.choice(SUFFIXES_AR)
        if rng.random() < spec.typo_rate:
            text = _typo(text, rng)
        label = intent
        if rng.random() < spec.label_noise:
            label = rng.choice(INTENTS)
        ts = spec.start + timedelta(seconds=rng.randrange(spec.days * 86400))
        rows.append(
            {
                "message_id": f"{id_prefix}-{i:06d}",
                "text": text.strip(),
                "intent": label,
                "lang": lang,
                "channel": rng.choices(CHANNELS, weights=[0.6, 0.25, 0.15])[0],
                "segment": rng.choices(SEGMENTS, weights=[0.7, 0.2, 0.1])[0],
                "event_time": ts.isoformat(),
            }
        )
    df = pd.DataFrame(rows).sort_values("event_time", kind="stable").reset_index(drop=True)
    return df


STANDARD_SPLITS = {
    # name: (spec, seed)
    "train": (SplitSpec(n=6000), 101),
    "val": (SplitSpec(n=1500), 202),
    "test": (SplitSpec(n=1500, start=datetime(2026, 3, 2, tzinfo=timezone.utc), days=14), 303),
    # Day 9 replay: same release, shifted population (more Arabic, more typos).
    "replay_baseline": (SplitSpec(n=2000, start=datetime(2026, 3, 16, tzinfo=timezone.utc), days=7), 404),
    "replay_shifted": (
        SplitSpec(n=2000, arabic_share=0.65, typo_rate=0.20, start=datetime(2026, 3, 23, tzinfo=timezone.utc), days=7),
        505,
    ),
}


def file_digest(path: str | Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return "sha256:" + h.hexdigest()


def frame_digest(df: pd.DataFrame) -> str:
    """Content digest independent of parquet encoder version."""
    h = hashlib.sha256()
    h.update("|".join(df.columns).encode())
    for row in df.itertuples(index=False):
        h.update(("\x1f".join(map(str, row)) + "\n").encode())
    return "sha256:" + h.hexdigest()


def write_standard_fixtures(out_dir: str | Path) -> dict:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    manifest = {}
    for name, (spec, seed) in STANDARD_SPLITS.items():
        df = make_split(spec, seed, id_prefix=name)
        path = out / f"{name}.parquet"
        df.to_parquet(path, index=False)
        manifest[name] = {"rows": len(df), "content_digest": frame_digest(df), "path": str(path)}
    return manifest


def load_split(name: str, data_dir: str | Path | None = None) -> pd.DataFrame:
    """Read a fixture split; the default directory is the repository's data/fixtures, from any cwd."""
    if data_dir is None:
        import os

        data_dir = Path(os.environ.get("MLOPS_LABS_ROOT", Path(__file__).resolve().parents[2])) / "data" / "fixtures"
    path = Path(data_dir) / f"{name}.parquet"
    if not path.exists():
        raise FileNotFoundError(f"{path} missing: run `make fixtures` first")
    return pd.read_parquet(path)
