#!/usr/bin/env python3
"""Message-to-Action unified demo: Facebook + Instagram + Email.

One brain, many doors. Sample patient messages from three channels are
triaged by Nemotron 3 Ultra using only the clinic's approved information:

- category: Price Question, Booking, Aftercare, Urgent, Other, Spam
- Korean summary for clinic staff
- extracted name / phone / preferred date / service
- draft reply in the patient's language (human approval required)
- safety flags for urgent symptoms

Results are saved to results.json, staff decisions go to approvals.json,
and a weekly-style report is printed. Nothing is sent anywhere.

Usage (Windows PowerShell):
    $env:NVIDIA_API_KEY = "nvapi-your-key-here"
    py -3.13 message_to_action.py              # triage all samples, save results
    py -3.13 message_to_action.py --limit 2    # first 2 only
    py -3.13 message_to_action.py --dry-run    # no model call
    py -3.13 message_to_action.py --approve    # review queue: approve/edit/reject
    py -3.13 message_to_action.py --report     # report from saved results
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
CATEGORIES = ["Price Question", "Booking", "Aftercare", "Urgent", "Other", "Spam"]

SYSTEM_PROMPT = """You are the message triage assistant for a Korean clinic that serves
Mongolian patients. Messages arrive from Facebook, Instagram, or email.
Use ONLY the approved clinic information provided. Return ONLY valid JSON,
no markdown, with exactly these keys:
{
  "category": one of "Price Question", "Booking", "Aftercare", "Urgent", "Other", "Spam",
  "priority": one of "low", "normal", "high", "urgent",
  "patient_language": "Mongolian", "Mongolian (Latin)", "Korean", "English", or other,
  "normalized_text": the patient message rewritten in proper Mongolian Cyrillic
                     if it was Latin-script Mongolian, otherwise "",
  "summary_ko": one short sentence in Korean for clinic staff,
  "extracted": {"name": null, "phone": null, "preferred_datetime": null, "service": null},
  "draft_reply": short polite reply in the patient's language, or "" for Spam,
  "safety_flag": "" or a short warning if symptoms sound urgent,
  "needs_human_approval": true
}
Rules:
- Mongolian patients often write Mongolian in Latin letters with chat
  abbreviations: "sain bn uu" = сайн байна уу (hello), "bna" = байна,
  "yu" = юу, "ve" = вэ, "hed" = хэд, "tsag" = цаг, "margaash" = маргааш,
  "ovdoj bna" = өвдөж байна (it hurts), "havdsan" = хавдсан (swollen).
  Understand it as Mongolian, set patient_language "Mongolian (Latin)",
  fill normalized_text with the Cyrillic version, and write the draft reply
  in the same Latin style the patient used. Keep Latin drafts short, simple
  sentences with common chat words only, for example:
  "Sain bn uu! Laser toning 1 udaa 99,000 won. Ta ner, utasnii dugaar,
  husen ognoo tsagaa ilgeene uu? Bid tsagiin huvaaria shalgaad hariu ogno.
  Bayarlalaa." and for urgent: "Sain uu. Havdsan, ovdoj bga bol shuud
  emnelegt holbogdooroi. Ih ovdoj bga bol oirhon turgen tuslamj ruu
  odooroi. Bid tand hurdan hariu ogno." Do not mix Cyrillic words into a
  Latin draft, and do not invent unusual transliterations.
- Never diagnose, never promise treatment results, never give medical advice.
- Quote prices only from the approved services list. Prices are in Korean
  won: always write them as e.g. "99,000 KRW" (Mongolian draft: "99,000 вон"),
  never as Mongolian tugrik. If the asked service is not listed, the draft
  must say staff will check and reply.
- Pain, bleeding, fever, strong swelling, or trouble breathing after
  treatment: category "Urgent", priority "urgent", safety_flag explains why,
  and the draft tells the patient to contact the clinic immediately or visit
  the nearest emergency room if severe.
- For booking requests, ask for any missing name, phone, or preferred time.
  Never confirm a booking; say staff will check the calendar and confirm.
- Never invent facts. Use null for missing extracted fields."""


def parse_model_json(text: str) -> dict:
    cleaned = text.strip()
    cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
    cleaned = re.sub(r"\s*```$", "", cleaned)
    try:
        return json.loads(cleaned)
    except json.JSONDecodeError:
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if not match:
            raise
        return json.loads(match.group(0))


def triage_message(message: dict, clinic: dict, api_key: str) -> dict:
    user_prompt = (
        "Approved clinic information:\n"
        + json.dumps(clinic, ensure_ascii=False, indent=2)
        + f"\n\nChannel: {message.get('channel', '')}\n"
        + f"Sender: {message.get('sender', '')}\n"
        + (f"Subject: {message['subject']}\n" if message.get("subject") else "")
        + f"\nMessage:\n{message.get('text', '')}"
    )
    payload = json.dumps(
        {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
            "max_tokens": 4096,
            "temperature": 0.2,
            "stream": False,
        }
    ).encode("utf-8")
    request = urllib.request.Request(
        API_URL,
        data=payload,
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=180) as response:
        data = json.loads(response.read().decode("utf-8"))
    result = parse_model_json(data["choices"][0]["message"]["content"])
    result["_tokens_used"] = (data.get("usage") or {}).get("total_tokens")
    return result


def dry_run_result(message: dict) -> dict:
    return {
        "category": "Other",
        "priority": "normal",
        "patient_language": message.get("language_hint", ""),
        "summary_ko": "(dry run) 모델 호출 없이 형식만 확인",
        "extracted": {"name": None, "phone": None, "preferred_datetime": None, "service": None},
        "draft_reply": "",
        "safety_flag": "",
        "needs_human_approval": True,
        "_tokens_used": 0,
    }


def print_result(message: dict, result: dict) -> None:
    print("=" * 72)
    print(f"[{message.get('channel', '?').upper()}] {message.get('sender', '')}")
    print(f"Patient: {message.get('text', '')}")
    print(f"\nCategory: {result.get('category')}  |  Priority: {result.get('priority')}"
          f"  |  Language: {result.get('patient_language')}")
    if result.get("normalized_text"):
        print(f"Normalized: {result['normalized_text']}")
    print(f"Staff summary (KO): {result.get('summary_ko')}")
    extracted = {k: v for k, v in (result.get("extracted") or {}).items() if v}
    if extracted:
        print(f"Extracted: {json.dumps(extracted, ensure_ascii=False)}")
    if result.get("safety_flag"):
        print(f"⚠️  SAFETY: {result['safety_flag']}")
    draft = (result.get("draft_reply") or "").strip()
    if draft:
        print("\nDraft reply (staff approval required before sending):")
        print(draft)
    if result.get("_tokens_used") is not None:
        print(f"\n[{result['_tokens_used']} tokens used]")


def load_json(path: str, default):
    p = Path(path)
    if not p.exists():
        return default
    return json.loads(p.read_text(encoding="utf-8"))


def save_json(path: str, data) -> None:
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def run_triage(args) -> int:
    messages = load_json(args.input, [])
    clinic = load_json(args.clinic, {})
    if args.limit:
        messages = messages[: args.limit]

    api_key = os.environ.get("NVIDIA_API_KEY")
    if not api_key and not args.dry_run:
        print("NVIDIA_API_KEY is not set.")
        print('PowerShell: $env:NVIDIA_API_KEY = "nvapi-your-key-here"')
        return 1

    records = []
    for message in messages:
        try:
            result = dry_run_result(message) if args.dry_run else triage_message(message, clinic, api_key)
        except urllib.error.HTTPError as error:
            print(f"Nvidia API error {error.code}: {error.read().decode('utf-8', 'replace')}")
            return 1
        except (json.JSONDecodeError, KeyError, IndexError) as error:
            print(f"Could not parse model reply for '{message.get('id')}': {error}")
            return 1
        print_result(message, result)
        records.append(
            {
                "id": message.get("id"),
                "channel": message.get("channel"),
                "sender": message.get("sender"),
                "patient_text": message.get("text"),
                "triaged_at": datetime.now(timezone.utc).isoformat(),
                "result": result,
                "status": "pending_approval",
            }
        )

    save_json(args.output, records)
    print("=" * 72)
    print(f"Saved {len(records)} results to {args.output}. Nothing was sent.")
    print("Next: py -3.13 message_to_action.py --approve")
    return 0


def run_approve(args) -> int:
    records = load_json(args.output, [])
    if not records:
        print(f"No results in {args.output}. Run triage first.")
        return 1
    approvals = load_json(args.approvals, [])
    decided = {a["id"] for a in approvals}
    pending = [r for r in records if r["id"] not in decided]
    if not pending:
        print("Approval queue is empty. All drafts already decided.")
        return 0

    for record in pending:
        result = record["result"]
        print("=" * 72)
        print(f"[{record['channel'].upper()}] {record['sender']} — {result.get('category')}"
              f" / {result.get('priority')}")
        print(f"Patient: {record['patient_text']}")
        print(f"Staff summary (KO): {result.get('summary_ko')}")
        if result.get("safety_flag"):
            print(f"⚠️  SAFETY: {result['safety_flag']}")
        print(f"\nDraft:\n{result.get('draft_reply') or '(no draft)'}")
        choice = input("\n[a]pprove  [e]dit  [r]eject  [s]kip > ").strip().lower()
        if choice == "s":
            continue
        final_text = result.get("draft_reply", "")
        if choice == "e":
            final_text = input("Edited reply > ").strip()
            decision = "edited"
        elif choice == "r":
            decision = "rejected"
        elif choice == "a":
            decision = "approved"
        else:
            print("Unknown choice, skipped.")
            continue
        approvals.append(
            {
                "id": record["id"],
                "decision": decision,
                "final_text": final_text if decision != "rejected" else "",
                "decided_at": datetime.now(timezone.utc).isoformat(),
            }
        )
        save_json(args.approvals, approvals)
        print(f"Saved: {decision}. (Demo only — reply is not sent automatically.)")

    print("=" * 72)
    print(f"Queue done. Decisions saved to {args.approvals}.")
    return 0


def run_report(args) -> int:
    records = load_json(args.output, [])
    if not records:
        print(f"No results in {args.output}. Run triage first.")
        return 1
    approvals = {a["id"]: a for a in load_json(args.approvals, [])}

    by_channel = Counter(r["channel"] for r in records)
    by_category = Counter(r["result"].get("category") for r in records)
    by_language = Counter(r["result"].get("patient_language") for r in records)
    urgent = [r for r in records if r["result"].get("priority") == "urgent"]
    decided = [a for a in approvals.values()]
    approved_clean = sum(1 for a in decided if a["decision"] == "approved")

    print("=" * 72)
    print("MESSAGE-TO-ACTION REPORT (demo data)")
    print(f"Total messages: {len(records)}")
    print(f"By channel:  {dict(by_channel)}")
    print(f"By category: {dict(by_category)}")
    print(f"By language: {dict(by_language)}")
    print(f"Urgent cases: {len(urgent)}")
    for r in urgent:
        print(f"  ⚠️  [{r['channel']}] {r['sender']}: {r['result'].get('safety_flag')}")
    if decided:
        rate = round(100 * approved_clean / len(decided))
        print(f"Drafts decided: {len(decided)} | approved without edit: {approved_clean} ({rate}%)")
    else:
        print("Drafts decided: 0 (run --approve to review the queue)")
    print("=" * 72)
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Message-to-Action unified demo")
    parser.add_argument("--input", default="sample_messages.json")
    parser.add_argument("--clinic", default="clinic_info.json")
    parser.add_argument("--output", default="results.json")
    parser.add_argument("--approvals", default="approvals.json")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true", help="Do not call the model")
    parser.add_argument("--approve", action="store_true", help="Review approval queue")
    parser.add_argument("--report", action="store_true", help="Print report from saved results")
    args = parser.parse_args()

    if args.approve:
        return run_approve(args)
    if args.report:
        return run_report(args)
    return run_triage(args)


if __name__ == "__main__":
    raise SystemExit(main())
