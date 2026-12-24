"""Send a line to Gemini and print what it really means, with the time each model took.

    python scripts/try_gemini.py
    python scripts/try_gemini.py "I'm down." --context "Want to get ramen?" --explain-in ja
    python scripts/try_gemini.py --compare

It uses the same prompt and fallback as the app, but saves nothing.
The free tier may use what you send to improve Google's products,
so do not paste private messages here.
"""

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from engine.checks import check_reading
from engine.models import LANGUAGE_NAMES, Reading, ReadRequest
from engine.prompts import read_prompt
from parts.config import load_settings
from parts.llm import GeminiClient, ModelError

SAMPLES = [
    ReadRequest(text="っつーか、勝手なこと言ってんじゃねえよ。", explain_in="en"),
    ReadRequest(
        text="Oh, tell me about it. I was up until three.",
        context=["This homework is taking forever."],
        explain_in="ja",
    ),
]
# What --compare runs: (model, thinking level)
COMPARISONS = [
    ("gemini-helium", "minimal"),
    ("gemini-helium", "low"),
    ("gemini-4-hydrogen", "low"),
]
# For --compare and higher thinking levels, where slow answers are expected.
LONG_TIMEOUT_S = 60


def ask(client: GeminiClient, request: ReadRequest) -> bool:
    start = time.perf_counter()

    def log(name: str, model: str, attempt: int, why: str = "", result: str = "", **rest) -> None:
        if name == "model_started":
            text = f"Asking {model}" + (" again" if attempt > 1 else "")
        else:
            text = f"{model}: {result}"
            if result == "answered":
                text += (
                    f" ({rest['thinking_tokens']} thinking + {rest['answer_tokens']} answer tokens)"
                )
        # Measured here, not by Gemini.
        print(f"[{time.perf_counter() - start:4.1f} s] {text}", flush=True)

    print()
    try:
        reading = client.ask(read_prompt(request, []), Reading, log).value
    except ModelError as error:
        print(f"No model could explain this line ({error.reason}).", file=sys.stderr)
        return False
    print(f"\n{request.text}")
    print(f"  Meaning:   {reading.meaning}")
    print(f"  Tone:      {reading.tone}")
    print(f"  Certainty: {reading.certainty}")
    for other in reading.alternatives:
        print(f"  Or:        {other}")
    for phrase in reading.phrases:
        print(f"  - {phrase.surface} ({phrase.standard_form or '-'}): {phrase.meaning}")
    if problem := check_reading(reading, request.text):
        print(f"  WARNING:   the app would reject this. {problem}")
    return True


def main() -> int:
    # Windows terminals do not always default to UTF-8, which Japanese needs.
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")

    parser = argparse.ArgumentParser(description="Explain a line of Japanese or English.")
    parser.add_argument("line", nargs="?", help="leave out to run two sample lines")
    parser.add_argument("--context", default="", help="what was said just before")
    parser.add_argument("--explain-in", choices=LANGUAGE_NAMES, default="en")
    parser.add_argument("--model", help="use only this model, with no fallback")
    parser.add_argument(
        "--thinking",
        choices=["minimal", "low", "medium", "high"],
        help="higher is slower, but may explain hard lines better",
    )
    parser.add_argument(
        "--compare", action="store_true", help="run one line through every model and show the times"
    )
    args = parser.parse_args()

    settings = load_settings()
    if not settings.gemini_api_key:
        print("No API key found. Copy .env.example to .env and add your key.", file=sys.stderr)
        return 1

    def make_client(**changes) -> GeminiClient:
        return GeminiClient(settings.gemini_api_key, settings.gemini.model_copy(update=changes))

    requests = SAMPLES
    if args.line:
        context = [args.context] if args.context else []
        requests = [ReadRequest(text=args.line, context=context, explain_in=args.explain_in)]

    if args.compare:
        for model, thinking in COMPARISONS:
            print(f"\n=== {model}, {thinking} thinking")
            client = make_client(
                models=[model], thinking=thinking, timeout_s=LONG_TIMEOUT_S, retry_waits_s=[]
            )
            ask(client, requests[0])
        return 0

    changes = {}
    if args.model:
        changes["models"] = [args.model]
    if args.thinking:
        changes |= {"thinking": args.thinking}
        if args.thinking != "minimal":
            changes |= {"timeout_s": LONG_TIMEOUT_S}
    client = make_client(**changes)
    return 0 if all([ask(client, request) for request in requests]) else 1


if __name__ == "__main__":
    sys.exit(main())
