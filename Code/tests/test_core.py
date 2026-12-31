# Tahakom MLOps course v6.4
import numpy as np

from mlopslab import INTENTS, MAX_LEN
from mlopslab.data import STANDARD_SPLITS, frame_digest, make_split
from mlopslab.metrics import ece, fit_temperature, psi, softmax
from mlopslab.redact import redact
from mlopslab.text import encode_batch, normalize


def test_fixtures_are_deterministic():
    spec, seed = STANDARD_SPLITS["val"]
    assert frame_digest(make_split(spec, seed, "val")) == frame_digest(make_split(spec, seed, "val"))


def test_fixtures_have_both_languages_and_all_intents():
    spec, seed = STANDARD_SPLITS["train"]
    df = make_split(spec, seed, "train")
    assert set(df.intent) == set(INTENTS)
    assert 0.15 < (df.lang == "ar").mean() < 0.35


def test_shifted_replay_is_more_arabic():
    a = make_split(*STANDARD_SPLITS["replay_baseline"][:1], STANDARD_SPLITS["replay_baseline"][1], "b")
    b = make_split(*STANDARD_SPLITS["replay_shifted"][:1], STANDARD_SPLITS["replay_shifted"][1], "s")
    assert (b.lang == "ar").mean() > (a.lang == "ar").mean() + 0.25


def test_arabic_normalization_removes_diacritics_and_unifies_alef():
    assert normalize("أَهلاً") == normalize("اهلا")
    enc = encode_batch(["فقدت بطاقتي", "I lost my card"])
    assert enc["input_ids"].shape == (2, MAX_LEN) and enc["attention_mask"].sum() > 0


def test_redaction_covers_saudi_identifiers_and_keeps_text():
    text, kinds = redact("call 0551234567, iqama 2123456789, mail a.b@x.com")
    assert "0551234567" not in text and "2123456789" not in text and "a.b@x.com" not in text
    assert {"phone", "national_id", "email"} <= set(kinds)
    assert redact("no identifiers here")[1] == []


def test_redaction_ignores_epoch_timestamps_in_json_log_lines():
    line = '{"ts": 1795682779.664, "event": "predict", "status": 200, "pii_kinds": ["national_id"]}'
    assert redact(line) == (line, [])
    assert "national_id" in redact("iqama 2123456789.")[1]          # a trailing full stop is not a decimal point


def test_psi_zero_for_identical_and_large_for_shift():
    assert psi([10, 10, 10], [10, 10, 10]) < 1e-9
    assert psi([90, 10], [30, 70]) > 0.25


def test_temperature_scaling_does_not_increase_ece_on_overconfident_logits():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 4, 2000)
    logits = rng.normal(size=(2000, 4))
    logits[np.arange(2000), y] += 1.0
    logits *= 4                                       # overconfident
    t = fit_temperature(logits, y)
    assert t > 1 and ece(softmax(logits, t), y) < ece(softmax(logits), y)


def test_setup_mlflow_reuses_an_experiment_a_parallel_worker_just_created(tmp_path, monkeypatch):
    # C03.1 Step 2: two HPO workers both see "no experiment" and both create it; the loser must not crash.
    import mlflow

    from mlopslab.tracking import setup_mlflow

    previous = mlflow.get_tracking_uri()
    uri = f"sqlite:///{tmp_path}/mlflow.db"
    monkeypatch.setenv("MLFLOW_TRACKING_URI", uri)
    try:
        mlflow.set_tracking_uri(uri)
        winner = mlflow.create_experiment("c03-hpo", artifact_location=tmp_path.as_uri())
        real = mlflow.get_experiment_by_name
        calls = []

        def checked_before_the_winner_created_it(name):
            calls.append(name)
            return None if len(calls) == 1 else real(name)

        monkeypatch.setattr(mlflow, "get_experiment_by_name", checked_before_the_winner_created_it)
        setup_mlflow("c03-hpo")
        assert mlflow.get_experiment_by_name("c03-hpo").experiment_id == winner
    finally:
        mlflow.set_tracking_uri(previous)
