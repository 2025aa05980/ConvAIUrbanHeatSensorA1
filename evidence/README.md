# Evidence: BITS Prayogshala screenshots and logs

Add only evidence that your group captures itself.

| File name | What to capture |
|---|---|
| `01_environment.png` | Prayogshala session with user/date visible, `python --version`, `pip freeze` |
| `02_pytest.png`, `pytest.log` | `python -m pytest -v 2>&1 \| tee evidence/pytest.log` |
| `03_startup.png` | `python -m src.app` |
| `04_health.png` | `curl http://127.0.0.1:5000/api/health` |
| `05_uc1.png` to `09_uc5.png` | One chat screenshot per use case |
| `10_negative.png` | Invalid ID and unapproved confirm |
| `11_metrics.log` | `python -m scripts.evaluate 2>&1 \| tee evidence/11_metrics.log` |

Do not capture passwords, tokens or personal data.
