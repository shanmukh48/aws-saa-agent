# AWS SAA-C03 Mock Test — Practice App

Practise for the **AWS Certified Solutions Architect Associate** exam
(SAA-C03) with **300 original scenario-based practice questions**.

> These questions are written fresh for this app, in the style of the real
> exam and from the official exam guide topics. They are **not real exam
> questions** and not exam dumps.

## The real exam, at a glance

| | |
| --- | --- |
| Exam code | SAA-C03 |
| Questions | 65 (50 scored + 15 unscored) |
| Time | 130 minutes |
| Question types | Multiple choice (1 of 4) and multiple response (2+ of 5) |
| Passing score | 720 out of 1000 (scaled) |
| Fee | $150 USD |
| Valid for | 3 years |

| Domain | Weight | Questions in this app |
| --- | --- | --- |
| 1. Design Secure Architectures | 30% | 90 |
| 2. Design Resilient Architectures | 26% | 78 |
| 3. Design High-Performing Architectures | 24% | 72 |
| 4. Design Cost-Optimized Architectures | 20% | 60 |
| **Total** | | **300** |

## How to run it on your Mac

```bash
cd aws-saa-mock-test
pip install -r requirements.txt
python3 -m streamlit run app.py
```

Then open http://localhost:8501 in your browser.

## What the app does

1. **Home** — the exam facts and your progress summary.
2. **Full Mock Exam** — 65 questions drawn at the real exam weights
   (20 secure, 17 resilient, 16 high-performing, 12 cost), a 130-minute
   countdown timer, one question at a time with Next / Previous and
   flag-for-review. At the end you get your score, an estimated scaled
   score against the 720 pass mark, a per-domain breakdown, and a review
   of every question with its explanation.
3. **Domain Quiz** — pick one domain, 10 or 20 questions, untimed, with
   the explanation shown right after each answer.
4. **Practice by Service** — pick one AWS service (S3, IAM, Lambda,
   CloudWatch, EC2, RDS, ...) and practise 10 or 20 questions on just
   that service. The home screen lists the services you have finished
   hands-on, with their question counts.
5. **Review Mistakes** — re-attempt every question you have answered
   wrong before.
6. **Progress** — a table of all past attempts plus accuracy by domain,
   so you can see your weak areas improve.

Your attempts are saved in `attempts.db` (SQLite, created automatically)
on your own computer. Nothing is uploaded anywhere, and no API key is
needed.

## Files

| File | What it is |
| --- | --- |
| `app.py` | The whole Streamlit app |
| `questions/domain1-secure.json` | 90 questions — Secure Architectures |
| `questions/domain2-resilient.json` | 78 questions — Resilient Architectures |
| `questions/domain3-high-performing.json` | 72 questions — High-Performing Architectures |
| `questions/domain4-cost.json` | 60 questions — Cost-Optimized Architectures |
| `requirements.txt` | Python packages (Streamlit only) |
| `validate_questions.py` | Checks the question bank: counts, fields, answers |
| `attempts.db` | Your saved attempts (created on first run) |

## How a question looks (JSON)

```json
{
  "id": "D1-001",
  "domain": 1,
  "topic": "IAM least privilege",
  "service": "IAM",
  "difficulty": "medium",
  "question": "A company runs an application on EC2 instances that need...",
  "options": ["...", "...", "...", "..."],
  "correct": [0],
  "explanation": "Why the correct answer is right...",
  "why_wrong": {
    "1": "Why option B is wrong...",
    "2": "Why option C is wrong...",
    "3": "Why option D is wrong..."
  }
}
```

- `correct` is a list of option numbers (starting at 0). One number for a
  single-answer question, two numbers for a "Select TWO" question.
- `why_wrong` has one entry per **incorrect** option, keyed by its number.
- `service` is the one main AWS service the question tests (e.g. "S3",
  "IAM", "Lambda", "CloudWatch"). It powers the **Practice by Service**
  mode. Minimums across the bank: S3 at least 20, IAM at least 20,
  Lambda at least 15, CloudWatch at least 10.

To add a question, copy one entry, give it the next free id, and run the
checker below.

## Check the question bank

```bash
python3 validate_questions.py
```

It loads all 300 questions and checks: the per-domain counts (90 / 78 /
72 / 60), every question has text, unique options, valid correct answers
and a non-empty explanation, no duplicated questions, and it simulates a
full 65-question mock draw at exam weights.
