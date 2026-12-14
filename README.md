# AI Automation Lab

A private lab for building AI automation systems, experimenting with AI agents, and learning by shipping small projects.

## Current stack

- **OpenCode** on Windows as the local coding agent
- **Nvidia Nemotron 3 Ultra** through Nvidia's free API as the model
- **Rumi** for planning, reviewing, and committing through GitHub
- **GitHub** as the shared home for code between PC and cloud

## First experiment

`nemotron_chat.py` sends one prompt to Nemotron 3 Ultra and prints the reply.

### Run it on Windows

1. Set your Nvidia API key for the current terminal session:

```powershell
$env:NVIDIA_API_KEY = "nvapi-your-key-here"
```

2. Run the script:

```powershell
python nemotron_chat.py "Give me one AI automation idea for a small business."
```

Never commit an API key to this repository. Keys belong in environment variables or secure credential storage only. The `.gitignore` file blocks common secret files, but it is not a substitute for care.

## Project 1: Inbox-to-Action v1

An email triage agent for small businesses. It classifies each email (Lead, Support, Billing, Spam/Newsletter, Urgent Human Needed), extracts key data, suggests who should handle it, and drafts a reply that a human must approve before sending. V1 uses sample emails only and sends nothing.

```powershell
$env:NVIDIA_API_KEY = "nvapi-your-key-here"
python inbox_to_action.py --limit 1
python inbox_to_action.py
```

Use `--dry-run` to test the script without calling the model.

## Workflow

1. Plan the task with Rumi.
2. Rumi commits code to this repository, or prepares a prompt for OpenCode.
3. On the PC, run `git pull`, then run and test the code with OpenCode.
4. Commit and push local changes from the PC.
5. Review the result together and iterate.

## Ideas to build

- An AI assistant that summarizes email and calendar each morning
- A content pipeline that turns saved videos into notes and tasks
- A small business automation that answers common customer questions
- A personal research agent that compares tools and prices

Pick one idea, build the smallest useful version, then improve it.

## Project 2: Message-to-Action unified demo (Facebook + Instagram + Email)

One brain, many doors. Sample patient messages for a fictional Seoul clinic
arrive from Facebook, Instagram, and email. The system classifies each one
(Price Question, Booking, Aftercare, Urgent, Other, Spam), writes a Korean
summary for staff, extracts name/phone/date/service, drafts a reply in the
patient's language using only `clinic_info.json` approved prices, and flags
urgent symptoms. Staff approve, edit, or reject drafts; a report summarizes
channels, categories, languages, urgent cases, and draft acceptance.

Safety: no diagnosis, no promised results, prices only from the approved
list, urgent symptoms escalate to staff. Nothing is sent automatically.

```powershell
$env:NVIDIA_API_KEY = "nvapi-your-key-here"
py -3.13 message_to_action.py            # triage samples, save results.json
py -3.13 message_to_action.py --approve  # review queue
py -3.13 message_to_action.py --report   # weekly-style report
py -3.13 message_to_action.py --dry-run  # no model call
```

`results.json` and `approvals.json` are gitignored: in a real pilot they may
contain patient data and must never be committed.
