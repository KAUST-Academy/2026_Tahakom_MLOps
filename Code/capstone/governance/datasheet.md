# Datasheet: ICOP support messages (training and evaluation data)

| Field | Value |
|---|---|
| Sources | synthetic ICOP fixtures (course), optionally banking77 (CC-BY-4.0) |
| Versions | fixture manifest digests (`data/fixtures/MANIFEST.json`); published partitions (`published/_manifest.json`) |
| Languages | English, Modern Standard Arabic (share recorded per window) |
| Personal data | messages may contain phone numbers, national/iqama ids, IBANs: redacted before logging and before any LLM call |
| Labels | intent (12 classes); production labels come from agent accept/edit/reject events |
| Known gaps | TODO: dialects (Gulf, Egyptian, Levantine) under-represented; call-transcript ASR errors not modelled |
| Retention | TODO: training snapshots, chat transcripts (30 days per ICOP policy), evaluation sets |
| Owner / contact | TODO |
