import shutil
from pathlib import Path
import numpy as np, pandas as pd, pytest
from cfdbot import config, funded

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def home(tmp_path, monkeypatch):
    shutil.copy(ROOT / "config.toml", tmp_path)
    monkeypatch.setattr(config, "HOME", tmp_path)
    monkeypatch.setattr(funded, "WAIT", 0)                         # test_wait.py covers the wait between a signal and its trade
    monkeypatch.setattr(config, "STATE", tmp_path / "state")
    for k in ("XAI_API_KEY", "PERPLEXITY_API_KEY", "SEC_CONTACT", "IG_DEMO_API_KEY", "IG_DEMO_USERNAME", "IG_DEMO_PASSWORD"):
        monkeypatch.setenv(k, "TEST-" + k)
    return tmp_path


@pytest.fixture
def close():
    r = np.random.default_rng(0)
    ix = pd.bdate_range("2022-01-03", periods=700)
    ms = list(config.load()["markets"])
    drift = r.normal(0, 0.0006, len(ms))
    return pd.DataFrame(100 * np.exp(np.cumsum(r.normal(drift, 0.01, (700, len(ms))), axis=0)), ix, ms)
