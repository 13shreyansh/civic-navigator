<div align="center">

# Civic Navigator

### AI-powered consumer complaint filing agent for Singapore that submits **real** complaints to the official CASE portal.

[The Problem](#the-problem) • [The Solution](#the-solution) • [How It Works](#how-it-works) • [Architecture](#architecture) • [Tech Stack](#tech-stack) • [Getting Started](#getting-started) • [Features](#key-features) • [CASE Coverage](#case-form-coverage) • [Limitations](#limitations)

![Python](https://img.shields.io/badge/Python-3.11-3776AB?logo=python&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI-GPT--4-412991?logo=openai&logoColor=white)
![TinyFish](https://img.shields.io/badge/TinyFish-Browser%20Agent-0EA5E9)
![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)
![OpenAI Hackathon Singapore 2025](https://img.shields.io/badge/OpenAI%20Hackathon-Singapore%202025-f97316)

</div>

---

## The Problem
Most consumers never escalate bad experiences into formal complaints.

In practice, this is a form-friction problem:
- Long multi-step forms with strict field rules.
- Unclear categories and legal wording.
- Time cost of figuring out the right portal and evidence format.
- Fear of making mistakes that invalidate submissions.

A commonly cited behavior pattern is that roughly **96% of dissatisfied consumers do not file formal complaints**. They abandon the process before submission.

## The Solution
**Civic Navigator** turns complaint filing into a guided chat + autonomous filing workflow:
- Users describe what happened in natural language.
- A GPT-4 intake agent collects mandatory CASE fields conversationally.
- A TinyFish browser agent opens the **real** CASE complaint portal at [`http://crdcomplaints.azurewebsites.net/`](http://crdcomplaints.azurewebsites.net/), navigates the 4-step form, fills fields, handles declaration consent, and submits.
- Users receive a real confirmation/case number and confirmation email sent by CASE.
- While filing runs, users get live status updates and a gamified consumer-rights quiz.

> This is not a simulation. It files complaints on the live CASE complaint system.

## How It Works
```text
+------------------+      +------------------+      +-----------------------+      +-------------------+      +-------------------------+
| User Chat Input  | ---> | GPT-4 Intake Bot | ---> | TinyFish Browser Agent| ---> | CASE Web Portal   | ---> | Confirmation + Email    |
| (Natural Language)|     | (Field Collection)|      | (4-Step Form Filing)  |      | (Real Submission) |      | (Real CASE Response)    |
+------------------+      +------------------+      +-----------------------+      +-------------------+      +-------------------------+
```

## Architecture
```text
                                +----------------------+
                                |      OpenAI GPT-4    |
                                |  Intake + Validation |
                                +----------+-----------+
                                           ^
                                           |
+----------------------+       +-----------+-----------+       +-------------------------+
| Frontend (HTML/CSS/JS)| <--> | Flask API Layer*      | <-->  | TinyFish Browser Agent |
| Chat + SSE + Quiz     |      | (Implemented: FastAPI)|       | (Web Automation)       |
+----------+-----------+       +-----------+-----------+       +------------+------------+
           ^                               |                                |
           |                               |                                v
           +-------------------------------+------------------------> +---------------------+
                                                                     | CASE Complaint Portal|
                                                                     | crdcomplaints...     |
                                                                     +---------------------+
```

\* Product narrative may refer to a Flask-style API layer; current implementation in this repository is **FastAPI (Python 3.11)**.

## Tech Stack
| Component | Technology | Purpose |
|---|---|---|
| Backend API | FastAPI (Python 3.11) | Routes, orchestration, SSE status streaming |
| LLM Intake | OpenAI GPT-4 | Conversational field collection + structured extraction |
| Browser Automation | TinyFish Agent API | End-to-end complaint filing in real portal |
| Frontend | Vanilla HTML/CSS/JS | Chat UI, verification UI, live status + quiz |
| Streaming | Server-Sent Events (SSE) | Real-time filing progress updates |
| Testing | Pytest | Backend validation and regression checks |

## Getting Started

### Prerequisites
- Python 3.11+
- `pip`
- OpenAI API key
- TinyFish API key

### Installation
```bash
git clone https://github.com/<your-username>/civic-navigator.git
cd civic-navigator

python -m venv .venv
source .venv/bin/activate  # Windows: .venv\Scripts\activate

pip install -r requirements.txt
cp .env.example .env
```

Update `.env`:
```env
OPENAI_API_KEY=your_openai_api_key_here
TINYFISH_API_KEY=your_tinyfish_api_key_here
FLASK_SECRET_KEY=your_flask_secret_key_here
```

### Run
```bash
uvicorn app:app --reload --port 8000
```

Open: [`http://127.0.0.1:8000`](http://127.0.0.1:8000)

### Run Tests
```bash
pytest tests/ -v
```

## Project Structure
```text
civic-navigator/
├── agent/
│   ├── __init__.py
│   ├── intake.py          # GPT-4 conversational intake logic
│   ├── router.py          # Complaint routing logic
│   └── executor.py        # TinyFish filing goal + SSE integration
├── templates/
│   ├── index.html         # Intake chat interface
│   ├── verify.html        # User review/edit before filing
│   └── status.html        # Live filing tracker + quiz
├── static/
├── tests/
│   └── __init__.py
├── app.py
├── requirements.txt
├── .env.example
├── .gitignore
├── LICENSE
└── README.md
```

## Key Features
- Natural-language complaint intake.
- Smart mandatory-field mapping for CASE complaint forms.
- Real-time filing progress with SSE.
- In-flow consumer-rights quiz with streak gamification.
- Real submission with real CASE confirmation response.
- Format-aware validation (NRIC fragment, date format, phone normalization, etc.).

## CASE Form Coverage
| CASE Step | Form Area | Civic Navigator Coverage |
|---|---|---|
| Step 1 | Personal Particulars | Salutation, names, NRIC fragment, gender, DOB year, contact, address |
| Step 2 | Vendor Address | Vendor name + address lookup fallback for mandatory vendor address fields |
| Step 3 | Complaint Information | Nature/industry selection, transaction metadata, desired outcome, summary |
| Step 4 | Declaration | Mandatory consent check + final submission |

## Limitations
- Scope is currently **Singapore-focused** (CASE filing flow).
- Typical filing run time is **~3-6 minutes** depending on portal latency.
- Vendor address may require auto-research fallback when not provided by user.
- Browser automation behavior depends on portal UI stability.

## Built For
**OpenAI Hackathon Singapore 2025**

This project demonstrates AI-assisted real-world civic workflow automation where conversational AI + browser agents reduce friction in formal consumer complaint filing.

<details>
<summary><strong>README Inspiration Benchmark (10 Hackathon Repos/Pages Reviewed)</strong></summary>

- https://github.com/pgasawa/origin
- https://github.com/ayushnoori/amanuensis
- https://github.com/treehacks
- https://github.com/topics/colpali
- https://github.com/54yyyu
- https://github.com/victoria-lo/Gameo
- https://github.com/amahjoor/Hackathons
- https://devpost.com/
- https://hackmit.org/
- https://www.treehacks.com/

</details>

## License
Distributed under the MIT License. See [`LICENSE`](LICENSE).
