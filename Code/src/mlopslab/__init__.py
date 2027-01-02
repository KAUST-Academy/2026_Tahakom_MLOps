# Tahakom MLOps course v6.7
"""Shared helpers for the MLOps course labs.

Every lab imports from here so data, tokenization, model shape and evidence
records stay identical from Day 1 to the capstone.
"""

__version__ = "2.1.0"

INTENTS = [
    "card_lost",
    "balance_inquiry",
    "transfer_failed",
    "bill_dispute",
    "sim_activation",
    "roaming_activation",
    "password_reset",
    "plan_upgrade",
    "refund_request",
    "network_outage",
    "account_closure",
    "fee_inquiry",
]

MAX_LEN = 64
VOCAB_BUCKETS = 32768
