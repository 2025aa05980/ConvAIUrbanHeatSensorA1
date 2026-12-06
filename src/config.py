"""Central, documented thresholds. Changing a value here changes behaviour everywhere."""
from __future__ import annotations

from pathlib import Path
import os

USE_LLM = os.environ.get("USE_LLM", "0") == "1"   # opt-in: needs a GPU + running Ollama
BASE_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = BASE_DIR / "data"

NEIGHBOR_RADIUS_KM = 1.5        # same zone AND within this great-circle distance
MIN_NEIGHBORS = 2               # eligible neighbours needed for a verdict
ANOMALY_DELTA_C = 2.0           # peak deviation from baseline that counts as anomalous
PEAK_HOURS = 3                  # consecutive hourly readings averaged for the peak
CORROBORATION_RATIO = 0.5       # neighbour must show >= this fraction of target delta
HEAT_CORROBORATION_MIN = 0.6    # share of neighbours needed to call a heat event
DRIFT_CORROBORATION_MAX = 0.34  # at most this share for a drift call
DRIFT_EXPLAINS_MIN = 0.5        # nominal drift curve explains >= this share of the gap
MIN_COVERAGE = 0.7             # share of expected hourly readings required for a verdict
MAX_CONFIDENCE = 0.95           # heuristic scores never claim certainty
MAX_MESSAGE_CHARS = 500
MAX_SESSIONS = 500
