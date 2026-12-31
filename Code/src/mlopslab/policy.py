# Tahakom MLOps course v6.4
"""Policy facts for the fictional provider "ICOP" used across the course.

One source of truth for: the capstone RAG policy corpus, the LLM judge set
(C03.2), the agent tasks (C07.2) and the production LLM evaluation (C09.1).
All values are invented for teaching; ICOP is not a real company.
"""
from __future__ import annotations

FACTS = {
    "card_replacement_fee": {"value": "25 SAR", "intent": "card_lost",
                             "en": "A replacement card costs 25 SAR and arrives within 3 business days.",
                             "ar": "تكلفة البطاقة البديلة 25 ريالا وتصل خلال 3 أيام عمل."},
    "card_block": {"value": "immediately in the app", "intent": "card_lost",
                   "en": "A lost or stolen card can be blocked immediately in the app under Cards > Freeze.",
                   "ar": "يمكن إيقاف البطاقة المفقودة فورا من التطبيق عبر البطاقات ثم تجميد."},
    "intl_transfer_fee": {"value": "15 SAR", "intent": "fee_inquiry",
                          "en": "International transfers cost a flat 15 SAR fee plus the exchange-rate margin.",
                          "ar": "رسوم التحويل الدولي 15 ريالا ثابتة إضافة إلى هامش سعر الصرف."},
    "transfer_pending": {"value": "2 business days", "intent": "transfer_failed",
                         "en": "Transfers pending more than 2 business days are investigated; the customer gets a case number.",
                         "ar": "التحويلات المعلقة أكثر من يومي عمل يتم التحقيق فيها ويحصل العميل على رقم حالة."},
    "refund_time": {"value": "5 to 7 business days", "intent": "refund_request",
                    "en": "Approved refunds return to the original payment method within 5 to 7 business days.",
                    "ar": "تعاد المبالغ المعتمدة إلى وسيلة الدفع الأصلية خلال 5 إلى 7 أيام عمل."},
    "bill_dispute_window": {"value": "60 days", "intent": "bill_dispute",
                            "en": "Bill charges can be disputed within 60 days of the invoice date.",
                            "ar": "يمكن الاعتراض على رسوم الفاتورة خلال 60 يوما من تاريخ الفاتورة."},
    "roaming_daily": {"value": "35 SAR per day", "intent": "roaming_activation",
                      "en": "The daily roaming package costs 35 SAR per day and covers GCC countries, Egypt and Turkey.",
                      "ar": "باقة التجوال اليومية بسعر 35 ريالا يوميا وتشمل دول الخليج ومصر وتركيا."},
    "sim_activation_time": {"value": "2 hours", "intent": "sim_activation",
                            "en": "A new or replacement SIM activates within 2 hours after identity verification.",
                            "ar": "تفعل الشريحة الجديدة أو البديلة خلال ساعتين بعد التحقق من الهوية."},
    "password_reset": {"value": "OTP in the app", "intent": "password_reset",
                       "en": "Passwords are reset in the app with a one-time code sent to the registered number; staff never ask for the code.",
                       "ar": "تتم إعادة تعيين كلمة المرور من التطبيق برمز لمرة واحدة يرسل للرقم المسجل ولا يطلب الموظفون الرمز أبدا."},
    "outage_credit": {"value": "credit after 24 hours", "intent": "network_outage",
                      "en": "Outages longer than 24 hours earn an automatic one-day service credit.",
                      "ar": "الانقطاع لأكثر من 24 ساعة يمنح رصيد خدمة ليوم واحد تلقائيا."},
    "closure_notice": {"value": "zero balance and 30 days notice", "intent": "account_closure",
                       "en": "Accounts close once the balance is zero; contract lines need 30 days notice.",
                       "ar": "يغلق الحساب عندما يكون الرصيد صفرا وتحتاج الخطوط التعاقدية إلى إشعار قبل 30 يوما."},
    "plan_upgrade": {"value": "next billing cycle", "intent": "plan_upgrade",
                     "en": "Plan upgrades take effect immediately; the price changes from the next billing cycle.",
                     "ar": "تسري ترقية الباقة فورا ويتغير السعر من دورة الفوترة التالية."},
    "data_retention": {"value": "30 days for chat logs", "intent": None,
                       "en": "Support chat transcripts are retained for 30 days, then deleted unless under an open dispute.",
                       "ar": "تحفظ محادثات الدعم 30 يوما ثم تحذف ما لم تكن ضمن نزاع مفتوح."},
}

BAD_VARIANTS = {   # plausible but wrong statements used to build flawed responses
    "card_replacement_fee": "A replacement card is free and arrives the same day.",
    "intl_transfer_fee": "International transfers have no fees at all.",
    "refund_time": "Refunds are instant.",
    "bill_dispute_window": "You can only dispute a bill within 7 days.",
    "roaming_daily": "Roaming costs 10 SAR per month for every country.",
    "sim_activation_time": "SIM activation takes up to two weeks.",
    "password_reset": "Please send me the one-time code so I can reset it for you.",
    "outage_credit": "We do not offer any compensation for outages.",
    "closure_notice": "Accounts can be closed with an outstanding balance.",
    "plan_upgrade": "Upgrades only start after 3 months.",
    "transfer_pending": "Pending transfers are cancelled automatically.",
    "card_block": "You must visit a branch to block a card.",
}


# What a correct reply must contain, per language: the decisive number or phrase of each
# fact, not the summary label in FACTS[...]["value"] (no reply says "OTP in the app").
# Arabic-Indic digits and the course normalizer's letter forms are accepted (fact_present).
FACT_CHECKS = {
    "card_replacement_fee": {"en": ["25"], "ar": ["25"]},
    "card_block": {"en": ["immediately"], "ar": ["فورا"]},
    "intl_transfer_fee": {"en": ["15"], "ar": ["15"]},
    "transfer_pending": {"en": ["2 business days"], "ar": ["يومي عمل"]},
    "refund_time": {"en": ["5 to 7"], "ar": ["5 الي 7"]},
    "bill_dispute_window": {"en": ["60 days"], "ar": ["60"]},
    "roaming_daily": {"en": ["35"], "ar": ["35"]},
    "sim_activation_time": {"en": ["2 hours"], "ar": ["ساعتين"]},
    "password_reset": {"en": ["one-time code"], "ar": ["رمز"]},
    "outage_credit": {"en": ["24 hours"], "ar": ["24"]},
    "closure_notice": {"en": ["30 days"], "ar": ["30"]},
    "plan_upgrade": {"en": ["next billing cycle"], "ar": ["دوره الفوتره التاليه"]},
    "data_retention": {"en": ["30 days"], "ar": ["30"]},
}
_INDIC = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def fact_present(fact: str, lang: str, draft: str) -> bool:
    """True when every decisive phrase of the fact appears in the draft (normalized, any digit script)."""
    from .text import normalize

    text = normalize(draft.translate(_INDIC))
    return all(normalize(x) in text for x in FACT_CHECKS[fact][lang])
