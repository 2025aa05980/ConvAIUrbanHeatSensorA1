"""Terminal chat with the assistant, for machines without a browser (e.g. the lab).
 
Usage:  python -m scripts.chat_cli          rules only (default)
        python -m scripts.chat_cli --llm    LLM NLU with regex fallback (start Ollama first)
Commands inside the chat:  /new  start a new session    /quit  exit
Each reply shows the parser used (llm or regex), the action statuses and the remembered context.
"""
from __future__ import annotations
 
import argparse
 
from src import config, nlu
from src.dialogue_manager import DialogueManager
from src.repository import Repository
 
 
def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true", help="use the LLM NLU (needs Ollama)")
    args = ap.parse_args()
 
    config.USE_LLM = args.llm
    last = {"source": "regex"}
    if args.llm:
        print("Warming up the model (first load on a fresh node can take ~100 s)...")
        print("Model ready." if nlu.warm_up() else "Warm-up failed: turns will fall back to regex.")
        real_llm_parse = nlu.llm_parse
 
        def tracked(*a, **kw):  # record which parser actually produced the result
            parsed = real_llm_parse(*a, **kw)
            last["source"] = parsed.source
            return parsed
 
        nlu.llm_parse = tracked
 
    manager = DialogueManager(Repository())
    session_id = None
    print(f"Mode: {'LLM + regex fallback' if args.llm else 'rules only'}.  /new = new session, /quit = exit\n")
    while True:
        try:
            text = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if text == "/quit":
            break
        if text == "/new":
            session_id = None
            print("-- new session: memory is empty --\n")
            continue
        last["source"] = "regex"
        body = manager.handle(text, session_id)
        session_id = body["session_id"]
        print("bot>", body["reply"])
        ctx = body["context"]
        window = (ctx["time_window"] or {}).get("label")
        statuses = ", ".join(f"{a['name']}={a['status']}" for a in body["actions"]) or "none"
        print(f"     [parser={last['source']}  intent={body['intent']}  actions={statuses}  "
              f"sensor={ctx['sensor_id']}  window={window}]\n")
 
 
if __name__ == "__main__":
    main()
 