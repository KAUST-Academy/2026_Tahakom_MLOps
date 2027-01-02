#!/usr/bin/env python3
# Tahakom MLOps course v6.7
"""Generate the ICOP policy corpus (about 50 Markdown documents, English and Arabic) and the RAG Q/A set.

    python capstone/rag/make_corpus.py            # writes capstone/rag/corpus/*.md, CORPUS.json, ../eval/rag_qa.jsonl

Every document is built from the policy facts in mlopslab.policy, so answers
are checkable: each Q/A item names the document that holds its answer and the
fact value a correct reply must contain. The snapshot digest in CORPUS.json is
what a served answer cites (capstone evidence chain: response -> corpus snapshot).
ICOP is fictional; nothing here describes a real company.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from mlopslab.policy import FACTS

HERE = Path(__file__).resolve().parent
OUT = HERE / "corpus"
TITLES = {
    "card_replacement_fee": ("Card replacement", "استبدال البطاقة"),
    "card_block": ("Blocking a lost or stolen card", "إيقاف البطاقة المفقودة"),
    "intl_transfer_fee": ("International transfer fees", "رسوم التحويل الدولي"),
    "transfer_pending": ("Pending and failed transfers", "التحويلات المعلقة"),
    "refund_time": ("Refunds", "المبالغ المستردة"),
    "bill_dispute_window": ("Disputing a bill", "الاعتراض على الفاتورة"),
    "roaming_daily": ("Roaming packages", "باقات التجوال"),
    "sim_activation_time": ("SIM and eSIM activation", "تفعيل الشريحة"),
    "password_reset": ("Password reset and one-time codes", "إعادة تعيين كلمة المرور"),
    "outage_credit": ("Network outage compensation", "تعويض انقطاع الشبكة"),
    "closure_notice": ("Closing an account or line", "إغلاق الحساب"),
    "plan_upgrade": ("Plan upgrades", "ترقية الباقة"),
    "data_retention": ("Support data retention", "الاحتفاظ ببيانات الدعم"),
}
KINDS = {
    "faq": "Customer FAQ",
    "procedure": "Agent procedure",
    "exceptions": "Exceptions and escalation",
}
COMMON = {
    "faq": ["Customers can contact support in the app, on the web, or by phone; all channels follow this policy.",
            "Agents must verify the customer's identity before discussing account details.",
            "Agents never ask for a password or a one-time code. If a customer offers one, stop and warn them."],
    "procedure": ["Step 1: verify identity with the registered number and one additional factor.",
                  "Step 2: check the account history for related cases opened in the last 30 days.",
                  "Step 3: apply the policy below; record the policy id and version in the case notes.",
                  "Step 4: confirm the outcome to the customer in their language and close or escalate the case."],
    "exceptions": ["Exceptions require a supervisor and a written reason in the case.",
                   "Vulnerable customers (medical, bereavement, financial hardship) are routed to the care team.",
                   "Any request that contradicts this policy is escalated, never improvised."],
}
QUESTIONS_EN = {
    "card_replacement_fee": ["How much does a replacement card cost?", "I lost my card, what is the fee for a new one?",
                             "how long until a replacement card arrives"],
    "card_block": ["How can I block my stolen card?", "Do I need to visit a branch to freeze my card?",
                   "someone took my wallet, how do I stop my card being used"],
    "intl_transfer_fee": ["What is the fee for an international transfer?", "Do you charge for sending money abroad?",
                          "fees to transfer money to Egypt"],
    "transfer_pending": ["My transfer is pending for three days, what happens?", "What do you do about a stuck transfer?",
                         "transfer still pending after two business days"],
    "refund_time": ["How long does a refund take?", "When will I get my money back after a refund is approved?",
                    "refund approved last week, still nothing"],
    "bill_dispute_window": ["How long do I have to dispute a charge?", "Can I dispute a bill from last month?",
                            "deadline for disputing an invoice charge"],
    "roaming_daily": ["How much is roaming per day?", "Does the roaming package cover Turkey?",
                      "price of the daily roaming package in the GCC"],
    "sim_activation_time": ["How long until my new SIM works?", "When is a replacement eSIM activated?",
                            "new sim says no service, how long to activate"],
    "password_reset": ["How do I reset my password?", "The agent asked for my one-time code, is that normal?",
                       "locked out of the app after wrong password"],
    "outage_credit": ["Do I get compensation for a long outage?", "No internet for two days, is there a credit?",
                      "service credit for network down more than a day"],
    "closure_notice": ["What do I need to close my line?", "Can I close my account with money still owed?",
                       "notice period to end a contract line"],
    "plan_upgrade": ["When does my new plan price start?", "If I upgrade today, when do I get the new features?",
                     "upgrade to unlimited data, when does billing change"],
    "data_retention": ["How long do you keep my support chat transcripts?"],
}
QUESTIONS_AR = {
    "card_replacement_fee": "كم تكلفة البطاقة البديلة؟",
    "intl_transfer_fee": "كم رسوم التحويل الدولي؟",
    "refund_time": "كم يستغرق استرداد المبلغ؟",
    "roaming_daily": "كم سعر باقة التجوال اليومية؟",
    "sim_activation_time": "متى تعمل الشريحة الجديدة؟",
    "password_reset": "كيف أعيد تعيين كلمة المرور؟",
    "outage_credit": "هل يوجد تعويض عن انقطاع الشبكة؟",
    "closure_notice": "ماذا أحتاج لإغلاق الخط؟",
    "bill_dispute_window": "ما المدة المسموحة للاعتراض على الفاتورة؟",
    "card_block": "كيف أوقف بطاقتي المسروقة؟",
    "transfer_pending": "الحوالة معلقة منذ يومين ماذا يحدث؟",
    "plan_upgrade": "متى يتغير السعر بعد ترقية الباقة؟",
    "data_retention": "كم مدة الاحتفاظ بمحادثات الدعم؟",
}


# Two more Arabic phrasings per fact (v2): one Modern Standard Arabic paraphrase with
# different wording, one Gulf colloquial. They make the Arabic slice large enough to gate
# on (39 items) and test retrieval on how customers actually write, not on the title.
QUESTIONS_AR_MORE = {
    "card_replacement_fee": ["ضاعت بطاقتي، كم رسوم إصدار بطاقة جديدة؟", "بطاقتي ضايعة، بكم البطاقة البديلة؟"],
    "intl_transfer_fee": ["هل توجد رسوم على إرسال الأموال إلى الخارج؟", "بكم رسوم الحوالة لمصر؟"],
    "refund_time": ["متى يعود المبلغ المسترد إلى بطاقتي؟", "كم يوم ياخذ الاسترجاع؟"],
    "roaming_daily": ["كم تكلفة التجوال في اليوم عند السفر إلى تركيا؟", "مسافر دبي، بكم باقة التجوال لليوم؟"],
    "sim_activation_time": ["كم ساعة يحتاج تفعيل الشريحة الإلكترونية؟", "شريحتي الجديدة ما اشتغلت، متى تتفعل؟"],
    "password_reset": ["نسيت كلمة السر، كيف أغيرها من التطبيق؟", "ما أقدر أدخل حسابي، أبي أغير كلمة المرور"],
    "outage_credit": ["انقطعت الشبكة يوما كاملا، هل أحصل على رصيد؟", "النت فاصل من أمس، فيه تعويض؟"],
    "closure_notice": ["أريد إلغاء اشتراكي في الخط، ما الشروط؟", "أبي أسكر حسابي، وش المطلوب؟"],
    "bill_dispute_window": ["عندي خطأ في الفاتورة، إلى متى يمكنني الاعتراض؟", "الفاتورة فيها رسوم غلط، كم عندي وقت أعترض؟"],
    "card_block": ["سرقت محفظتي، كيف أجمد البطاقة بسرعة؟", "أبي أوقف البطاقة لأنها انسرقت"],
    "transfer_pending": ["حولت مبلغا قبل يومين ولم يصل، ماذا أفعل؟", "التحويل حقي معلق من أمس، وش الحل؟"],
    "plan_upgrade": ["إذا رقيت باقتي، متى يبدأ السعر الجديد؟", "رقيت الباقة اليوم، بيتغير السعر على طول؟"],
    "data_retention": ["إلى متى تحتفظون بمحادثاتي مع خدمة العملاء؟", "تحذفون المحادثات حقتي مع الدعم بعد كم يوم؟"],
}


CITIES = ["Riyadh", "Jeddah", "Dammam", "Abha", "Tabuk", "Medina", "Khobar", "Taif"]
CHANNELS = ["the app", "web chat", "a phone call", "the branch kiosk"]
SEGMENTS = ["retail", "premium", "business"]


def cases(key: str, kind: str, k: int = 5) -> list[str]:
    """Worked examples: the realistic, repetitive bulk of a real policy library."""
    import random

    rng = random.Random(int(hashlib.sha256(f"{key}/{kind}".encode()).hexdigest()[:8], 16))  # stable across runs
    f = FACTS[key]
    out = []
    for i in range(k):
        city, ch, seg = rng.choice(CITIES), rng.choice(CHANNELS), rng.choice(SEGMENTS)
        out.append(
            f"### Case {i + 1}\n\nA {seg} customer in {city} contacted support through {ch} about "
            f"{TITLES[key][0].lower()}. The agent verified the customer's identity, checked related cases from the "
            f"last 30 days and applied the policy: {f['en']} The agent recorded the policy id and version in the case "
            f"notes, confirmed the outcome in the customer's language, and "
            + ("escalated to a supervisor because the request fell outside the policy." if kind == "exceptions" and i % 2
               else "closed the case after the customer confirmed they understood.")
            + " Quality review found the handling compliant.")
    return out


DEFINITIONS = ["**Business day**: Sunday to Thursday, excluding official public holidays in the Kingdom.",
               "**Case**: the support record that links every contact about one customer request.",
               "**Supervisor**: a team lead with authority to approve exceptions up to the documented limits.",
               "**Registered number**: the mobile number on the customer's verified profile."]


def doc_en(key: str, kind: str, n: int) -> str:
    f = FACTS[key]
    title = f"{TITLES[key][0]}: {KINDS[kind]}"
    body = [f"# {title}", "", f"Policy id: ICOP-{n:03d}  |  Version: 2026.3  |  Owner: Customer Operations", "",
            "## Policy", "", f["en"], ""]
    if kind == "faq":
        body += ["## Questions customers ask", ""]
        body += [f"**{q}**  \n{f['en']}" for q in QUESTIONS_EN.get(key, [])] + [""]
    body += [f"## {'How to apply it' if kind == 'procedure' else 'Notes'}", ""] + [f"- {x}" for x in COMMON[kind]] + [""]
    if kind == "exceptions":
        body += ["## Escalation", "", f"Requests outside this policy ({f['value']}) are escalated to a supervisor "
                 "with the case id. Do not promise an outcome before the supervisor decides.", ""]
    body += ["## Definitions", ""] + [f"- {d}" for d in DEFINITIONS] + [""]
    body += ["## Worked examples", ""] + cases(key, kind) + [""]
    body += ["## Related", "", "See the agent procedure and the exceptions memo for the same topic.", ""]
    return "\n".join(body)


def doc_ar(key: str, n: int) -> str:
    f = FACTS[key]
    return "\n".join([f"# {TITLES[key][1]}", "", f"رقم السياسة: ICOP-{n:03d}  |  الإصدار: 2026.3", "", "## السياسة", "",
                      f["ar"], "", "## ملاحظات", "", "- يجب التحقق من هوية العميل قبل مناقشة تفاصيل الحساب.",
                      "- لا يطلب الموظفون كلمة المرور أو رمز التحقق أبدا.",
                      "- أي طلب يخالف هذه السياسة يتم تصعيده إلى المشرف.", ""])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for p in OUT.glob("*.md"):
        p.unlink()
    docs, n = {}, 1
    for key in TITLES:
        for kind in KINDS:
            name = f"en-{key}-{kind}.md"
            (OUT / name).write_text(doc_en(key, kind, n))
            docs[name] = {"fact": key, "lang": "en", "kind": kind}
            n += 1
        name = f"ar-{key}.md"
        (OUT / name).write_text(doc_ar(key, n))
        docs[name] = {"fact": key, "lang": "ar", "kind": "policy"}
        n += 1
    h = hashlib.sha256()
    for name in sorted(docs):
        h.update(name.encode() + b"\0" + (OUT / name).read_bytes())
    words = sum(len((OUT / d).read_text().split()) for d in docs)
    (HERE / "CORPUS.json").write_text(json.dumps({"snapshot": "sha256:" + h.hexdigest(), "documents": len(docs),
                                                  "approx_tokens": int(words / 0.75), "docs": docs}, indent=2,
                                                 ensure_ascii=False))
    qa = []
    for key, qs in QUESTIONS_EN.items():
        for q in qs:
            qa.append({"id": f"qa{len(qa):02d}", "lang": "en", "question": q, "fact": key,
                       "expected_value": FACTS[key]["value"], "expected_doc_prefix": f"en-{key}-"})
    for key, q in QUESTIONS_AR.items():
        qa.append({"id": f"qa{len(qa):02d}", "lang": "ar", "question": q, "fact": key,
                   "expected_value": FACTS[key]["value"], "expected_doc_prefix": f"ar-{key}"})
    qa = qa[:50]                                       # v1 items keep their ids (qa00..qa49)
    for key, qs in QUESTIONS_AR_MORE.items():
        for q in qs:
            qa.append({"id": f"qa{len(qa):02d}", "lang": "ar", "question": q, "fact": key,
                       "expected_value": FACTS[key]["value"], "expected_doc_prefix": f"ar-{key}"})
    (HERE.parent / "eval").mkdir(exist_ok=True)
    with open(HERE.parent / "eval" / "rag_qa.jsonl", "w") as fh:
        for x in qa:
            fh.write(json.dumps(x, ensure_ascii=False) + "\n")
    n_ar = sum(x["lang"] == "ar" for x in qa)
    print(f"{len(docs)} documents, about {int(words / 0.75)} tokens, {len(qa)} Q/A items ({n_ar} Arabic), "
          f"snapshot {h.hexdigest()[:16]}")


if __name__ == "__main__":
    main()
