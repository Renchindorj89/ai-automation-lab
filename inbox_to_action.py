#!/usr/bin/env python3
"""Inbox-to-Action v1: classify sample emails with Nemotron 3 Ultra.

For each email the model returns structured JSON with:
- category: Lead, Support, Billing, Spam/Newsletter, or Urgent Human Needed
- priority: low, normal, high, or urgent
- summary and extracted key data
- suggested route (who or what should handle it next)
- a draft reply that a human must approve before sending

Nothing is sent and no real inbox is touched in v1.

Usage (Windows PowerShell):
    $env:NVIDIA_API_KEY = "nvapi-your-key-here"
    python inbox_to_action.py
    python inbox_to_action.py --limit 1
    python inbox_to_action.py --dry-run
"""

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "nvidia/nemotron-3-ultra-550b-a55b"
CATEGORIES = ["Lead", "Support", "Billing", "Spam/Newsletter", "Urgent Human Needed"]

SYSTEM_PROMPT = """You are an email triage agent for a small business.
Classify the email and return ONLY valid JSON, no markdown, with exactly these keys:
{
  "category": one of "Lead", "Support", "Billing", "Spam/Newsletter", "Urgent Human Needed",
  "priority": one of "low", "normal", "high", "urgent",
  "summary": one short sentence,
  "extracted": object with any useful fields you find, such as company, contact_name,
               phone, budget, timeline, order_number, invoice_number, error_message,
  "suggested_route": who or what should handle this next, in a few words,
  "draft_reply": a short, friendly draft reply, or "" if no reply is needed,
  "needs_human_approval": true
}
Never invent facts that are not in the email. Use null for missing extracted fields."""


def build_prompt(email: dict) -> str:
    return (
        f"From: {email.get('from', '')}\n"
        f"Subject: {email.get('subject', '')}\n\n"
        f"{email.get('body', '')}"
    )


def parse_model_json(text: str) -> dict:
    """Parse JSON from the model, tolerating code fences or stray prose."""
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


def triage_email(email: dict, api_key: str) -> dict:
    payload = json.dumps(
        {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": build_prompt(email)},
            ],
            "max_tokens": 2048,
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

    content = data["choices"][0]["message"]["content"]
    result = parse_model_json(content)
    result["_tokens_used"] = (data.get("usage") or {}).get("total_tokens")
    return result


def dry_run_result(email: dict) -> dict:
    return {
        "category": "Lead",
        "priority": "normal",
        "summary": f"(dry run) Would triage: {email.get('subject', '')}",
        "extracted": {},
        "suggested_route": "dry run, no model call made",
        "draft_reply": "",
        "needs_human_approval": True,
        "_tokens_used": 0,
    }


def print_result(email: dict, result: dict) -> None:
    print("=" * 72)
    print(f"From:    {email.get('from', '')}")
    print(f"Subject: {email.get('subject', '')}")
    print(f"Category: {result.get('category')}  |  Priority: {result.get('priority')}")
    print(f"Summary:  {result.get('summary')}")
    print(f"Route:    {result.get('suggested_route')}")
    extracted = {k: v for k, v in (result.get("extracted") or {}).items() if v}
    if extracted:
        print(f"Extracted: {json.dumps(extracted, ensure_ascii=False)}")
    draft = (result.get("draft_reply") or "").strip()
    if draft:
        print("\nDraft reply (human approval required before sending):")
        print(draft)
    if result.get("_tokens_used") is not None:
        print(f"\n[{result['_tokens_used']} tokens used]")


def main() -> int:
    parser = argparse.ArgumentParser(description="Inbox-to-Action email triage v1")
    parser.add_argument("--input", default="sample_emails.json", help="JSON file with sample emails")
    parser.add_argument("--limit", type=int, default=None, help="Only triage the first N emails")
    parser.add_argument("--dry-run", action="store_true", help="Do not call the model")
    args = parser.parse_args()

    emails = json.loads(Path(args.input).read_text(encoding="utf-8"))
    if args.limit:
        emails = emails[: args.limit]

    api_key = os.environ.get("NVIDIA_API_KEY")
    if not api_key and not args.dry_run:
        print("NVIDIA_API_KEY is not set.")
        print('PowerShell: $env:NVIDIA_API_KEY = "nvapi-your-key-here"')
        return 1

    for email in emails:
        try:
            result = dry_run_result(email) if args.dry_run else triage_email(email, api_key)
        except urllib.error.HTTPError as error:
            print(f"Nvidia API error {error.code}: {error.read().decode('utf-8', 'replace')}")
            return 1
        except (json.JSONDecodeError, KeyError, IndexError) as error:
            print(f"Could not parse model reply for '{email.get('subject')}': {error}")
            return 1
        print_result(email, result)

    print("=" * 72)
    print("Done. No emails were sent. Every draft needs human approval.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
