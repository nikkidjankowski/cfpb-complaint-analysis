"""Classify CFPB complaint narratives with a local Ollama model.

Uses llama3.1:8b through the Ollama chat API at OLLAMA_HOST
(default http://127.0.0.1:11434). No API key is required.

Appends each result to the output CSV as soon as it is classified, and
skips Complaint IDs already saved there, so a crash or rerun does not
lose finished rows.

By default only the first 10 data rows are sent. Pass --limit to change that.
"""

import argparse
import csv
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

MODEL = "llama3.1:8b"

ROOT_CAUSES = (
    "Account frozen or closed",
    "Unauthorized transaction",
    "Money not posted",
    "Fee or offer mismatch",
    "Scam payment",
    "Merchant dispute denied",
    "Debt or credit not updated",
    "Other",
)

OUTPUT_FIELDS = ("Complaint ID", "root_cause", "severity")

SYSTEM_PROMPT = """You classify one consumer complaint. Reply with JSON only.

root_cause must be exactly one of these labels:
- Account frozen or closed: the company froze, closed, or blocked the account, or held the balance
- Unauthorized transaction: a charge, withdrawal, or account the consumer did not make
- Money not posted: a deposit, transfer, or payment was held, lost, or misapplied by the company
- Fee or offer mismatch: fees, interest, or rewards did not match what was promised
- Scam payment: the consumer sent money themselves after being deceived
- Merchant dispute denied: a problem with a merchant, and the company denied the dispute
- Debt or credit not updated: a report, collection, or title is still wrong after the debt was paid or settled
- Other: anything else

Choose the single best label for what went wrong from the consumer's point of view.

severity is an integer from 1 to 5:
1 = confused or asking for help, with little or no money lost
2 = inconvenience or a small, unclear loss
3 = a clear unresolved money problem or a blocked account
4 = a large loss, trapped funds, or many failed attempts to fix it
5 = money is gone, or the consumer threatens legal action

Strings of X characters, such as XXXX, are redacted names, dates, places, or amounts. Ignore them. Do not invent what they stand for.
"""

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "properties": {
        "root_cause": {"type": "string", "enum": list(ROOT_CAUSES)},
        "severity": {"type": "integer", "minimum": 1, "maximum": 5},
    },
    "required": ["root_cause", "severity"],
}


def ollama_base() -> str:
    return os.environ.get("OLLAMA_HOST", "http://127.0.0.1:11434").rstrip("/")


def parse_args() -> argparse.Namespace:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        type=Path,
        default=here / "CFPB_NC_July2026_narratives_only.csv",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=here / "complaint_classifications.csv",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=10,
        help="How many rows from the top of the input file to classify (default: 10).",
    )
    return parser.parse_args()


def load_done(path: Path) -> set[str]:
    if not path.exists() or path.stat().st_size == 0:
        return set()
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        if reader.fieldnames is None:
            return set()
        return {
            (row.get("Complaint ID") or "").strip()
            for row in reader
            if (row.get("Complaint ID") or "").strip()
        }


def append_result(path: Path, complaint_id: str, root_cause: str, severity: int) -> None:
    new_file = not path.exists() or path.stat().st_size == 0
    with path.open("a", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=OUTPUT_FIELDS)
        if new_file:
            writer.writeheader()
        writer.writerow(
            {
                "Complaint ID": complaint_id,
                "root_cause": root_cause,
                "severity": severity,
            }
        )
        handle.flush()
        os.fsync(handle.fileno())


def parse_classification(text: str) -> tuple[str, int]:
    cleaned = text.strip()
    if cleaned.startswith("```"):
        cleaned = cleaned.strip("`")
        if cleaned.lower().startswith("json"):
            cleaned = cleaned[4:]
        cleaned = cleaned.strip()
    start = cleaned.find("{")
    end = cleaned.rfind("}")
    if start == -1 or end == -1:
        raise ValueError(f"model did not return JSON: {text[:300]!r}")
    data = json.loads(cleaned[start : end + 1])
    root_cause = data.get("root_cause")
    if root_cause not in ROOT_CAUSES:
        raise ValueError(f"unexpected root_cause: {root_cause!r}")
    severity = data.get("severity")
    if isinstance(severity, float) and severity.is_integer():
        severity = int(severity)
    if isinstance(severity, str) and severity.isdigit():
        severity = int(severity)
    if not isinstance(severity, int) or isinstance(severity, bool) or not 1 <= severity <= 5:
        raise ValueError(f"unexpected severity: {severity!r}")
    return root_cause, severity


def classify(narrative: str) -> tuple[str, int]:
    body = {
        "model": MODEL,
        "stream": False,
        "format": SCHEMA,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": narrative.strip() or "(The complaint narrative is empty.)",
            },
        ],
        "options": {"temperature": 0},
    }
    request = urllib.request.Request(
        f"{ollama_base()}/api/chat",
        data=json.dumps(body).encode("utf-8"),
        headers={"content-type": "application/json"},
        method="POST",
    )
    delay = 2.0
    last_error = "request failed"
    for attempt in range(4):
        try:
            with urllib.request.urlopen(request, timeout=300) as response:
                payload = json.loads(response.read().decode("utf-8"))
            content = ((payload.get("message") or {}).get("content")) or ""
            return parse_classification(content)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")
            last_error = f"HTTP {error.code}: {detail[:500]}"
            if error.code == 404:
                raise SystemExit(
                    f"{last_error}\nModel {MODEL} is not available. Pull it with: ollama pull {MODEL}"
                ) from error
            if error.code not in (408, 409, 429, 500, 503) or attempt == 3:
                raise RuntimeError(last_error) from error
        except urllib.error.URLError as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, ConnectionRefusedError) or "refused" in str(reason).lower():
                raise SystemExit(
                    f"Could not reach Ollama at {ollama_base()}. Start it with: ollama serve"
                ) from error
            last_error = str(error)
            if attempt == 3:
                raise RuntimeError(last_error) from error
        except (TimeoutError, json.JSONDecodeError, ValueError) as error:
            last_error = str(error)
            if attempt == 3:
                raise RuntimeError(last_error) from error
        time.sleep(delay)
        delay *= 2
    raise RuntimeError(last_error)


def main() -> int:
    args = parse_args()
    if args.limit < 1:
        print("--limit must be at least 1.", file=sys.stderr)
        return 1
    if not args.input.exists():
        print(f"Input file not found: {args.input}", file=sys.stderr)
        return 1

    with args.input.open(newline="", encoding="utf-8-sig") as handle:
        rows = list(csv.DictReader(handle))
    batch = rows[: args.limit]
    done = load_done(args.output)

    failures = 0
    for index, row in enumerate(batch, start=1):
        complaint_id = (row.get("Complaint ID") or "").strip()
        if not complaint_id:
            print(f"[{index}/{len(batch)}] skipped a row with no Complaint ID", file=sys.stderr)
            failures += 1
            continue
        if complaint_id in done:
            print(f"[{index}/{len(batch)}] {complaint_id} already saved")
            continue
        narrative = row.get("Consumer complaint narrative") or ""
        try:
            root_cause, severity = classify(narrative)
        except SystemExit:
            raise
        except Exception as error:
            print(f"[{index}/{len(batch)}] {complaint_id} failed: {error}", file=sys.stderr)
            failures += 1
            continue
        append_result(args.output, complaint_id, root_cause, severity)
        done.add(complaint_id)
        print(
            json.dumps(
                {
                    "Complaint ID": complaint_id,
                    "root_cause": root_cause,
                    "severity": severity,
                }
            )
        )

    saved = len(done & {((row.get("Complaint ID") or "").strip()) for row in batch})
    print(f"Saved {saved} of {len(batch)} rows to {args.output}")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
