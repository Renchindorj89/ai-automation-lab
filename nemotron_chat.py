#!/usr/bin/env python3
"""Send one prompt to Nvidia Nemotron 3 Ultra and print the reply.

Usage:
    python nemotron_chat.py "Your question here"

Set NVIDIA_API_KEY in your environment first. Never hard-code the key
in this file or commit it to Git.
"""

import json
import os
import sys
import urllib.error
import urllib.request

API_URL = "https://integrate.api.nvidia.com/v1/chat/completions"
MODEL = "nvidia/nemotron-3-ultra-550b-a55b"


def main() -> int:
    api_key = os.environ.get("NVIDIA_API_KEY")
    if not api_key:
        print("NVIDIA_API_KEY is not set.")
        print('PowerShell: $env:NVIDIA_API_KEY = "nvapi-your-key-here"')
        return 1

    prompt = " ".join(sys.argv[1:]) or "Hello, what model are you?"
    payload = json.dumps(
        {
            "model": MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "max_tokens": 1024,
            "temperature": 0.6,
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

    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            data = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        print(f"Nvidia API error {error.code}: {error.read().decode('utf-8', 'replace')}")
        return 1

    choices = data.get("choices") or []
    if not choices:
        print("No reply returned:", json.dumps(data, indent=2))
        return 1

    print(choices[0]["message"]["content"])
    usage = data.get("usage") or {}
    if usage:
        print(f"\n[{usage.get('total_tokens', '?')} tokens used]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
