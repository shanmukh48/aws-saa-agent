# AWS SAA-C03 Mock Test — Practice App
# ---------------------------------------
# A Streamlit app to practise for the AWS Certified Solutions Architect
# Associate exam (SAA-C03).
#
# How to run it (from this folder):
#     python3 -m streamlit run app.py
# Then open http://localhost:8501 in your browser.
#
# The 300 practice questions are original questions written for this app.
# They are NOT real exam questions. They follow the style and the topics of
# the official SAA-C03 exam guide so you can practise choosing the best
# design — which is the skill the real exam tests.
#
# Files in this folder:
#   app.py               — this file (the whole app)
#   questions/           — one JSON file per exam domain
#   requirements.txt     — the Python packages the app needs (just Streamlit)
#   attempts.db          — created automatically; stores your past attempts
#   validate_questions.py — a checker that proves the question bank is valid

import json
import random
import sqlite3
import time
from datetime import datetime
from pathlib import Path

import streamlit as st

# ---------------------------------------------------------------------------
# 1. Basic settings — where the files live, and the exam facts
# ---------------------------------------------------------------------------

# The folder this file lives in. All other paths are built from it, so the
# app works no matter where you run it from.
BASE_DIR = Path(__file__).parent
QUESTIONS_DIR = BASE_DIR / "questions"
DB_PATH = BASE_DIR / "attempts.db"

# The real exam facts. The mock exam copies the question count and the time.
EXAM_QUESTIONS = 65          # 65 questions in the real exam
EXAM_MINUTES = 130           # 130 minutes in the real exam
PASS_SCALED_SCORE = 720      # you need 720 out of 1000 to pass
EXAM_FEE = "$150"            # exam fee in US dollars

# How many questions each domain contributes to one 65-question mock exam.
# These follow the real exam weights: 30% / 26% / 24% / 20%.
MOCK_DRAW = {1: 20, 2: 17, 3: 16, 4: 12}   # 20 + 17 + 16 + 12 = 65

DOMAIN_NAMES = {
    1: "Design Secure Architectures",
    2: "Design Resilient Architectures",
    3: "Design High-Performing Architectures",
    4: "Design Cost-Optimized Architectures",
}

# ---------------------------------------------------------------------------
# 2. The database — where your attempts are saved (SQLite, built into Python)
# ---------------------------------------------------------------------------

def get_connection():
    """Open the SQLite database file (creates it if it does not exist)."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row   # rows behave like dictionaries
    return conn


def init_db():
    """Create the two tables if they do not exist yet."""
    conn = get_connection()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS attempts (
            id       INTEGER PRIMARY KEY AUTOINCREMENT,
            date     TEXT,      -- when the attempt happened, e.g. 2026-12-01 09:15
            mode     TEXT,      -- 'mock', 'quiz' or 'mistakes'
            domain   INTEGER,   -- the domain for a quiz, or NULL for a full mock
            total    INTEGER,   -- how many questions were in the attempt
            correct  INTEGER,   -- how many you got right
            scaled   INTEGER,   -- estimated scaled score (mock exams only)
            seconds  INTEGER    -- how long the attempt took, in seconds
        )
        """
    )
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS answers (
            attempt_id   INTEGER,  -- which attempt this answer belongs to
            question_id  TEXT,     -- e.g. 'D1-042'
            selected     TEXT,     -- your chosen option numbers, e.g. '0' or '0,2'
            correct      INTEGER   -- 1 if right, 0 if wrong
        )
        """
    )
    conn.commit()
    conn.close()


def save_attempt(mode, domain, total, correct, scaled, seconds, answers):
    """Save one finished attempt plus every answer, and return its id."""
    conn = get_connection()
    cur = conn.execute(
        "INSERT INTO attempts (date, mode, domain, total, correct, scaled, seconds)"
        " VALUES (?, ?, ?, ?, ?, ?, ?)",
        (datetime.now().strftime("%Y-%m-%d %H:%M"), mode, domain,
         total, correct, scaled, seconds),
    )
    attempt_id = cur.lastrowid
    for question_id, (selected, is_correct) in answers.items():
        conn.execute(
            "INSERT INTO answers (attempt_id, question_id, selected, correct)"
            " VALUES (?, ?, ?, ?)",
            (attempt_id, question_id, ",".join(str(s) for s in selected),
             1 if is_correct else 0),
        )
    conn.commit()
    conn.close()
    return attempt_id


# ---------------------------------------------------------------------------
# 3. Loading the questions from the JSON files
# ---------------------------------------------------------------------------

def load_questions():
    """Read every JSON file in questions/ and return one flat list.

    Each question is a dictionary with:
        id, domain, topic, difficulty, question, options,
        correct (list of option numbers), explanation, why_wrong
    """
    questions = []
    for path in sorted(QUESTIONS_DIR.glob("*.json")):
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        questions.extend(data["questions"])
    return questions


def questions_by_domain(questions):
    """Group the flat list into {domain number: [questions]}."""
    grouped = {1: [], 2: [], 3: [], 4: []}
    for q in questions:
        grouped[q["domain"]].append(q)
    return grouped


def draw_mock_exam(questions):
    """Draw 65 questions at the real exam weights and shuffle them."""
    grouped = questions_by_domain(questions)
    picked = []
    for domain, count in MOCK_DRAW.items():
        # random.sample picks `count` different questions, no repeats.
        picked.extend(random.sample(grouped[domain], count))
    random.shuffle(picked)   # mix the domains together, like the real exam
    return picked


def is_correct(question, selected):
    """True when the selected option numbers exactly match the answer."""
    return sorted(selected) == sorted(question["correct"])


def scaled_score(correct, total):
    """Estimate the real exam's scaled score (100–1000) from a percentage.

    This is only an estimate — AWS does not publish its exact formula.
    A scaled score of 720 is the pass mark, which works out to roughly
    69% correct on this simple linear scale.
    """
    if total == 0:
        return 0
    return round(100 + (correct / total) * 900)


def format_time(seconds):
    """Turn seconds into 'H:MM:SS', e.g. 3720 -> '1:02:00'."""
    seconds = max(0, int(seconds))
    hours, rest = divmod(seconds, 3600)
    minutes, secs = divmod(rest, 60)
    return f"{hours}:{minutes:02d}:{secs:02d}"


def letter(index):
    """Turn an option number into a letter: 0 -> 'A', 1 -> 'B', ..."""
    return chr(ord("A") + index)


# ---------------------------------------------------------------------------
# 4. Small display helpers — used by several pages
# ---------------------------------------------------------------------------

def show_question(q, number, total, key_prefix, allow_answer=True):
    """Show one question and return the option numbers the user picked.

    For a single-answer question this is a radio button list.
    For a 'Select TWO' question it is a set of checkboxes.
    Returns [] when the user has not picked anything yet.
    """
    st.markdown(f"**Question {number} of {total}** — {q['topic']} ({q['difficulty']})")
    st.markdown(f"### {q['question']}")
    picked = []
    if len(q["correct"]) == 1:
        # Single answer: radio buttons, one choice.
        choice = st.radio(
            "Choose one answer:",
            options=list(range(len(q["options"]))),
            format_func=lambda i: f"{letter(i)}. {q['options'][i]}",
            key=f"{key_prefix}_q{number}",
            index=None,   # nothing selected at first
        )
        if choice is not None:
            picked = [choice]
    else:
        # Multiple response: one checkbox per option.
        st.write(f"Select {len(q['correct'])} answers:")
        for i, option in enumerate(q["options"]):
            if st.checkbox(f"{letter(i)}. {option}", key=f"{key_prefix}_q{number}_opt{i}"):
                picked.append(i)
    return picked


def show_explanation(q, selected):
    """Show whether the answer was right, the correct answer, and why."""
    if is_correct(q, selected):
        st.success("Correct!")
    else:
        st.error("Not quite — see the correct answer below.")
    correct_letters = ", ".join(letter(i) for i in q["correct"])
    st.markdown(f"**Correct answer: {correct_letters}**")
    st.markdown(f"**Why:** {q['explanation']}")
    for index, reason in sorted(q["why_wrong"].items(), key=lambda kv: int(kv[0])):
        st.markdown(f"- **{letter(int(index))}:** {reason}")


def per_domain_results(questions, answers):
    """Count correct answers per domain. Returns {domain: (correct, total)}."""
    result = {1: [0, 0], 2: [0, 0], 3: [0, 0], 4: [0, 0]}
    for q in questions:
        selected = answers.get(q["id"], [])
        result[q["domain"]][1] += 1
        if is_correct(q, selected):
            result[q["domain"]][0] += 1
    return {d: (c, t) for d, (c, t) in result.items()}


# ---------------------------------------------------------------------------
# 5. Page: Home — exam facts and your progress so far
# ---------------------------------------------------------------------------

def page_home(questions):
    st.title("AWS Solutions Architect Associate — Mock Test Practice")
    st.write(
        "Practise for the **SAA-C03** exam with 300 original scenario-based "
        "questions. They are written in the style of the real exam, from the "
        "official exam guide — they are **not** real exam questions."
    )

    st.subheader("The real exam, at a glance")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Questions", str(EXAM_QUESTIONS))
    col2.metric("Time", f"{EXAM_MINUTES} minutes")
    col3.metric("Pass mark", f"{PASS_SCALED_SCORE} / 1000")
    col4.metric("Exam fee", EXAM_FEE)

    st.write("**The four domains and their weights:**")
    grouped = questions_by_domain(questions)
    for domain in (1, 2, 3, 4):
        weight = {1: 30, 2: 26, 3: 24, 4: 20}[domain]
        st.write(
            f"- **Domain {domain}: {DOMAIN_NAMES[domain]}** — {weight}% "
            f"({len(grouped[domain])} questions in this app)"
        )

    st.subheader("Services you have finished hands-on")
    st.write(
        "You learn one service by building it, then test yourself on it "
        "straight away. Use **Practice by Service** below to quiz yourself "
        "on just one service."
    )
    service_counts = {}
    for q in questions:
        service = q.get("service", "")
        service_counts[service] = service_counts.get(service, 0) + 1
    for service in ("S3", "IAM", "Lambda", "CloudWatch"):
        st.write(f"- **{service}** — {service_counts.get(service, 0)} questions")

    st.subheader("Your progress so far")
    conn = get_connection()
    rows = conn.execute(
        "SELECT mode, total, correct, scaled FROM attempts ORDER BY id"
    ).fetchall()
    conn.close()
    if not rows:
        st.write("No attempts yet. Start with a **Domain Quiz** to warm up, "
                 "or take a **Full Mock Exam** when you feel ready.")
        return
    mocks = [r for r in rows if r["mode"] == "mock"]
    total_correct = sum(r["correct"] for r in rows)
    total_answered = sum(r["total"] for r in rows)
    col1, col2, col3 = st.columns(3)
    col1.metric("Attempts", str(len(rows)))
    col2.metric("Overall accuracy",
                f"{round(100 * total_correct / total_answered)}%")
    if mocks:
        best = max(r["scaled"] for r in mocks if r["scaled"] is not None)
        col3.metric("Best mock scaled score", f"{best} / 1000")
    else:
        col3.metric("Best mock scaled score", "—")


# ---------------------------------------------------------------------------
# 6. Page: Full Mock Exam — 65 questions, 130 minutes, like the real exam
# ---------------------------------------------------------------------------

def start_mock(questions):
    """Set up a fresh mock exam in the session state."""
    st.session_state.mock_questions = draw_mock_exam(questions)
    st.session_state.mock_answers = {}     # question id -> selected options
    st.session_state.mock_index = 0        # which question is on screen
    st.session_state.mock_start = time.time()
    st.session_state.mock_submitted = False
    st.session_state.mock_flagged = set()  # question ids flagged for review
    st.session_state.mock_seconds = None


def submit_mock():
    """Mark the mock exam finished, score it, and save it to the database."""
    questions = st.session_state.mock_questions
    answers = st.session_state.mock_answers
    correct = sum(1 for q in questions if is_correct(q, answers.get(q["id"], [])))
    seconds = int(time.time() - st.session_state.mock_start)
    st.session_state.mock_seconds = seconds
    st.session_state.mock_submitted = True
    save_attempt(
        mode="mock",
        domain=None,
        total=len(questions),
        correct=correct,
        scaled=scaled_score(correct, len(questions)),
        seconds=seconds,
        answers={q["id"]: (answers.get(q["id"], []),
                           is_correct(q, answers.get(q["id"], [])))
                 for q in questions},
    )


def page_mock(questions):
    st.title("Full Mock Exam")
    st.write(
        f"{EXAM_QUESTIONS} questions, {EXAM_MINUTES} minutes — the same as "
        "the real exam. You can move back and forth, flag questions to "
        "review, and submit at the end. If the time runs out, the exam "
        "submits itself."
    )

    # Not started yet: show the start button.
    if "mock_questions" not in st.session_state:
        if st.button("Start mock exam", type="primary"):
            start_mock(questions)
            st.rerun()
        return

    # Time check: how much time is left?
    elapsed = int(time.time() - st.session_state.mock_start)
    remaining = EXAM_MINUTES * 60 - elapsed
    if remaining <= 0 and not st.session_state.mock_submitted:
        st.warning("Time is up! Submitting your exam now.")
        submit_mock()
        st.rerun()

    # Results screen, shown after submitting.
    if st.session_state.mock_submitted:
        show_mock_results()
        if st.button("Start a new mock exam"):
            start_mock(questions)
            st.rerun()
        return

    # The exam is running: show the timer and the current question.
    st.sidebar.markdown(f"### Time left: {format_time(remaining)}")
    answered = len(st.session_state.mock_answers)
    st.sidebar.markdown(f"Answered: {answered} / {EXAM_QUESTIONS}")

    exam_questions = st.session_state.mock_questions
    index = st.session_state.mock_index
    q = exam_questions[index]

    # Save the current answer into the session state on every re-run.
    picked = show_question(q, index + 1, len(exam_questions), "mock")
    if picked:
        st.session_state.mock_answers[q["id"]] = picked
    elif q["id"] in st.session_state.mock_answers and not picked:
        # The user cleared the answer: remove it.
        del st.session_state.mock_answers[q["id"]]

    col1, col2, col3 = st.columns(3)
    if col1.button("Previous", disabled=(index == 0)):
        st.session_state.mock_index -= 1
        st.rerun()
    if col2.button("Flag for review"):
        st.session_state.mock_flagged.add(q["id"])
        st.success("Flagged — you can come back to it before submitting.")
    if col3.button("Next", disabled=(index == len(exam_questions) - 1)):
        st.session_state.mock_index += 1
        st.rerun()

    if st.session_state.mock_flagged:
        st.write("Flagged questions: "
                 + ", ".join(sorted(st.session_state.mock_flagged)))

    st.divider()
    unanswered = len(exam_questions) - len(st.session_state.mock_answers)
    st.write(f"You still have **{unanswered}** unanswered question(s).")
    if st.button("Submit exam", type="primary"):
        submit_mock()
        st.rerun()


def show_mock_results():
    """The results page after a mock exam is submitted."""
    questions = st.session_state.mock_questions
    answers = st.session_state.mock_answers
    correct = sum(1 for q in questions if is_correct(q, answers.get(q["id"], [])))
    total = len(questions)
    scaled = scaled_score(correct, total)
    st.header("Your results")
    col1, col2, col3 = st.columns(3)
    col1.metric("Score", f"{correct} / {total}")
    col2.metric("Accuracy", f"{round(100 * correct / total)}%")
    col3.metric("Estimated scaled score", f"{scaled} / 1000")
    if scaled >= PASS_SCALED_SCORE:
        st.success(f"Well done — {scaled} is above the {PASS_SCALED_SCORE} "
                   "pass mark! (This is an estimate, not the real score.)")
    else:
        st.warning(f"{scaled} is below the {PASS_SCALED_SCORE} pass mark. "
                   "Look at the per-domain breakdown below and keep practising.")
    st.write(f"Time taken: {format_time(st.session_state.mock_seconds or 0)}")

    st.subheader("Score by domain")
    for domain, (c, t) in per_domain_results(questions, answers).items():
        st.write(f"- **Domain {domain}: {DOMAIN_NAMES[domain]}** — "
                 f"{c} / {t} correct ({round(100 * c / t)}%)")

    st.subheader("Review every question")
    for i, q in enumerate(questions, start=1):
        with st.expander(f"Question {i}: {q['topic']}"):
            st.write(q["question"])
            selected = answers.get(q["id"], [])
            if selected:
                st.write("Your answer: "
                         + ", ".join(letter(s) for s in selected))
            else:
                st.write("Your answer: (not answered)")
            show_explanation(q, selected)


# ---------------------------------------------------------------------------
# 7. Page: Domain Quiz — short untimed practice, instant feedback
# ---------------------------------------------------------------------------

def page_quiz(questions):
    st.title("Domain Quiz")
    st.write("Pick one domain and practise 10 or 20 questions, untimed. "
             "You get the explanation right after each answer.")

    grouped = questions_by_domain(questions)

    # Step 1: choose the domain and the size, then start.
    if "quiz_questions" not in st.session_state:
        domain = st.selectbox(
            "Which domain?",
            options=[1, 2, 3, 4],
            format_func=lambda d: f"Domain {d}: {DOMAIN_NAMES[d]}",
        )
        size = st.selectbox("How many questions?", options=[10, 20])
        if st.button("Start quiz", type="primary"):
            picked = random.sample(grouped[domain], size)
            st.session_state.quiz_questions = picked
            st.session_state.quiz_domain = domain
            st.session_state.quiz_index = 0
            st.session_state.quiz_answers = {}
            st.session_state.quiz_checked = False
            st.session_state.quiz_start = time.time()
        return

    # Step 2: the quiz is running.
    quiz_questions = st.session_state.quiz_questions
    index = st.session_state.quiz_index
    q = quiz_questions[index]
    picked = show_question(q, index + 1, len(quiz_questions), "quiz")

    if not st.session_state.quiz_checked:
        if st.button("Check answer", type="primary", disabled=not picked):
            st.session_state.quiz_answers[q["id"]] = picked
            st.session_state.quiz_checked = True
            st.rerun()
    else:
        show_explanation(q, st.session_state.quiz_answers[q["id"]])
        if index < len(quiz_questions) - 1:
            if st.button("Next question"):
                st.session_state.quiz_index += 1
                st.session_state.quiz_checked = False
                st.rerun()
        else:
            if st.button("Finish quiz"):
                answers = st.session_state.quiz_answers
                correct = sum(1 for item in quiz_questions
                              if is_correct(item, answers.get(item["id"], [])))
                seconds = int(time.time() - st.session_state.quiz_start)
                save_attempt(
                    mode="quiz",
                    domain=st.session_state.quiz_domain,
                    total=len(quiz_questions),
                    correct=correct,
                    scaled=None,
                    seconds=seconds,
                    answers={item["id"]: (answers.get(item["id"], []),
                                          is_correct(item, answers.get(item["id"], [])))
                             for item in quiz_questions},
                )
                st.success(f"Quiz finished: {correct} / {len(quiz_questions)} "
                           f"correct ({round(100 * correct / len(quiz_questions))}%).")
                for key in ("quiz_questions", "quiz_domain", "quiz_index",
                            "quiz_answers", "quiz_checked", "quiz_start"):
                    st.session_state.pop(key, None)
                st.rerun()


# ---------------------------------------------------------------------------
# 8. Page: Practice by Service — short quiz on ONE service only
# ---------------------------------------------------------------------------

def page_service(questions):
    st.title("Practice by Service")
    st.write("Finished a service hands-on? Test yourself on just that "
             "service, straight away — 10 or 20 SAA-style questions, with "
             "the explanation shown right after each answer.")

    # Group the questions by their service tag.
    by_service = {}
    for q in questions:
        by_service.setdefault(q.get("service", "Other"), []).append(q)
    # The services he has finished hands-on come first in the list.
    hands_on = ["S3", "IAM", "Lambda", "CloudWatch"]
    ordered = [s for s in hands_on if s in by_service]
    ordered += sorted(s for s in by_service if s not in hands_on)

    # Step 1: choose the service and the size, then start.
    if "svc_questions" not in st.session_state:
        service = st.selectbox(
            "Which service?",
            options=ordered,
            format_func=lambda s: f"{s} ({len(by_service[s])} questions)",
        )
        size = st.selectbox("How many questions?", options=[10, 20])
        if st.button("Start practice", type="primary"):
            picked = random.sample(by_service[service], min(size, len(by_service[service])))
            st.session_state.svc_questions = picked
            st.session_state.svc_service = service
            st.session_state.svc_index = 0
            st.session_state.svc_answers = {}
            st.session_state.svc_checked = False
            st.session_state.svc_start = time.time()
        return

    # Step 2: the practice round is running.
    svc_questions = st.session_state.svc_questions
    index = st.session_state.svc_index
    q = svc_questions[index]
    picked = show_question(q, index + 1, len(svc_questions), "svc")

    if not st.session_state.svc_checked:
        if st.button("Check answer", type="primary", disabled=not picked):
            st.session_state.svc_answers[q["id"]] = picked
            st.session_state.svc_checked = True
            st.rerun()
    else:
        show_explanation(q, st.session_state.svc_answers[q["id"]])
        if index < len(svc_questions) - 1:
            if st.button("Next question"):
                st.session_state.svc_index += 1
                st.session_state.svc_checked = False
                st.rerun()
        else:
            if st.button("Finish practice"):
                answers = st.session_state.svc_answers
                correct = sum(1 for item in svc_questions
                              if is_correct(item, answers.get(item["id"], [])))
                seconds = int(time.time() - st.session_state.svc_start)
                save_attempt(
                    mode="service",
                    domain=None,
                    total=len(svc_questions),
                    correct=correct,
                    scaled=None,
                    seconds=seconds,
                    answers={item["id"]: (answers.get(item["id"], []),
                                          is_correct(item, answers.get(item["id"], [])))
                             for item in svc_questions},
                )
                st.success(f"Practice finished: {correct} / {len(svc_questions)} "
                           f"correct on {st.session_state.svc_service} "
                           f"({round(100 * correct / len(svc_questions))}%).")
                for key in ("svc_questions", "svc_service", "svc_index",
                            "svc_answers", "svc_checked", "svc_start"):
                    st.session_state.pop(key, None)
                st.rerun()


# ---------------------------------------------------------------------------
# 9. Page: Review Mistakes — practise the questions you got wrong before
# ---------------------------------------------------------------------------

def page_mistakes(questions):
    st.title("Review Mistakes")
    st.write("These are questions you answered wrong in a past mock exam or "
             "quiz. Answer them again until they stick.")

    by_id = {q["id"]: q for q in questions}
    conn = get_connection()
    rows = conn.execute(
        "SELECT DISTINCT question_id FROM answers WHERE correct = 0"
    ).fetchall()
    conn.close()
    wrong_ids = [r["question_id"] for r in rows if r["question_id"] in by_id]
    if not wrong_ids:
        st.write("No mistakes saved yet — take a quiz or a mock exam first, "
                 "and any question you miss will show up here.")
        return

    # Reuse the quiz flow, but with the wrong questions as the question list.
    if "quiz_questions" not in st.session_state:
        st.write(f"You have **{len(wrong_ids)}** question(s) to review.")
        if st.button("Start reviewing", type="primary"):
            picked = [by_id[qid] for qid in wrong_ids]
            random.shuffle(picked)
            st.session_state.quiz_questions = picked
            st.session_state.quiz_domain = None
            st.session_state.quiz_index = 0
            st.session_state.quiz_answers = {}
            st.session_state.quiz_checked = False
            st.session_state.quiz_start = time.time()
        return

    quiz_questions = st.session_state.quiz_questions
    index = st.session_state.quiz_index
    q = quiz_questions[index]
    picked = show_question(q, index + 1, len(quiz_questions), "mistakes")

    if not st.session_state.quiz_checked:
        if st.button("Check answer", type="primary", disabled=not picked):
            st.session_state.quiz_answers[q["id"]] = picked
            st.session_state.quiz_checked = True
            st.rerun()
    else:
        show_explanation(q, st.session_state.quiz_answers[q["id"]])
        if index < len(quiz_questions) - 1:
            if st.button("Next question"):
                st.session_state.quiz_index += 1
                st.session_state.quiz_checked = False
                st.rerun()
        else:
            if st.button("Finish review"):
                answers = st.session_state.quiz_answers
                correct = sum(1 for item in quiz_questions
                              if is_correct(item, answers.get(item["id"], [])))
                seconds = int(time.time() - st.session_state.quiz_start)
                save_attempt(
                    mode="mistakes",
                    domain=None,
                    total=len(quiz_questions),
                    correct=correct,
                    scaled=None,
                    seconds=seconds,
                    answers={item["id"]: (answers.get(item["id"], []),
                                          is_correct(item, answers.get(item["id"], [])))
                             for item in quiz_questions},
                )
                st.success(f"Review finished: {correct} / {len(quiz_questions)} "
                           "correct this time.")
                for key in ("quiz_questions", "quiz_domain", "quiz_index",
                            "quiz_answers", "quiz_checked", "quiz_start"):
                    st.session_state.pop(key, None)
                st.rerun()


# ---------------------------------------------------------------------------
# 10. Page: Progress — every past attempt in one table
# ---------------------------------------------------------------------------

def page_progress(questions):
    st.title("Progress")
    st.write("Every mock exam, quiz and review you finished, newest first. "
             "Watch the per-domain accuracy climb as you practise.")

    conn = get_connection()
    rows = conn.execute(
        "SELECT id, date, mode, domain, total, correct, scaled, seconds"
        " FROM attempts ORDER BY id DESC"
    ).fetchall()
    conn.close()
    if not rows:
        st.write("No attempts yet.")
        return

    table = []
    for r in rows:
        table.append({
            "Date": r["date"],
            "Type": r["mode"],
            "Domain": (f"Domain {r['domain']}" if r["domain"] else "—"),
            "Score": f"{r['correct']} / {r['total']}",
            "Accuracy": f"{round(100 * r['correct'] / r['total'])}%",
            "Scaled score": (str(r["scaled"]) if r["scaled"] is not None else "—"),
            "Time": format_time(r["seconds"]),
        })
    st.table(table)

    # Per-domain accuracy across ALL attempts, from the saved answers.
    by_id = {q["id"]: q for q in questions}
    conn = get_connection()
    answer_rows = conn.execute(
        "SELECT question_id, correct FROM answers"
    ).fetchall()
    conn.close()
    st.subheader("Accuracy by domain (all attempts)")
    for domain in (1, 2, 3, 4):
        total = sum(1 for r in answer_rows
                    if r["question_id"] in by_id
                    and by_id[r["question_id"]]["domain"] == domain)
        right = sum(1 for r in answer_rows
                    if r["question_id"] in by_id
                    and by_id[r["question_id"]]["domain"] == domain
                    and r["correct"] == 1)
        if total:
            st.write(f"- **Domain {domain}: {DOMAIN_NAMES[domain]}** — "
                     f"{right} / {total} ({round(100 * right / total)}%)")
        else:
            st.write(f"- **Domain {domain}: {DOMAIN_NAMES[domain]}** — "
                     "no answers yet")


# ---------------------------------------------------------------------------
# 11. Main — the sidebar menu that switches between the pages
# ---------------------------------------------------------------------------

def main():
    st.set_page_config(
        page_title="AWS SAA-C03 Mock Test Practice",
        page_icon="☁️",
    )
    init_db()
    questions = load_questions()

    st.sidebar.title("SAA-C03 Practice")
    page = st.sidebar.radio(
        "Go to:",
        options=["Home", "Full Mock Exam", "Domain Quiz",
                 "Practice by Service", "Review Mistakes", "Progress"],
    )
    st.sidebar.write(f"{len(questions)} practice questions loaded.")

    if page == "Home":
        page_home(questions)
    elif page == "Full Mock Exam":
        page_mock(questions)
    elif page == "Domain Quiz":
        page_quiz(questions)
    elif page == "Practice by Service":
        page_service(questions)
    elif page == "Review Mistakes":
        page_mistakes(questions)
    else:
        page_progress(questions)


if __name__ == "__main__":
    main()
