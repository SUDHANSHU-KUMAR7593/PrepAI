"""Database-driven learning analytics and rule-based recommendations."""

import json

from core.models import (
    AnswerEvaluation,
    Bookmark,
    LearningNote,
    MockInterview,
    PracticeAttempt,
    QuestionSession,
    TutorInteraction,
)


def parse_json_list(raw: str) -> list:
    """Parse a JSON-encoded list safely."""
    try:
        data = json.loads(raw)
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, TypeError):
        return []


def build_topic_performance(user) -> list[dict]:
    """Aggregate real practice accuracy, evaluation scores, and mock scores per topic."""
    topic_map: dict[str, dict] = {}

    def _ensure(name: str) -> dict:
        key = name.strip().lower() or "general"
        if key not in topic_map:
            topic_map[key] = {
                "topic": key,
                "attempts": 0,
                "graded": 0,
                "correct": 0,
                "scores": [],
                "difficulties": set(),
            }
        return topic_map[key]

    for a in PracticeAttempt.objects.filter(user=user):
        entry = _ensure(a.topic)
        entry["attempts"] += 1
        if a.is_correct is not None:
            entry["graded"] += 1
            if a.is_correct:
                entry["correct"] += 1
        if a.score is not None:
            entry["scores"].append(float(a.score))
        if a.difficulty:
            entry["difficulties"].add(a.difficulty)

    for iv in MockInterview.objects.filter(user=user, status="completed"):
        if iv.overall_score is not None:
            entry = _ensure(iv.topic)
            entry["scores"].append(float(iv.overall_score))
            if iv.difficulty:
                entry["difficulties"].add(iv.difficulty)

    for ev in AnswerEvaluation.objects.filter(user=user):
        entry = _ensure(ev.topic)
        entry["scores"].append(float(ev.score))
        if ev.difficulty:
            entry["difficulties"].add(ev.difficulty)

    results = []
    for key, stats in topic_map.items():
        accuracy = (
            round(stats["correct"] / stats["graded"] * 100, 1)
            if stats["graded"] > 0
            else None
        )
        avg_score = (
            round(sum(stats["scores"]) / len(stats["scores"]), 1)
            if stats["scores"]
            else None
        )
        # Strength score normalizes accuracy (0-100) or avg_score*10 (0-100)
        strength_pct = (
            accuracy
            if accuracy is not None
            else (round(avg_score * 10, 1) if avg_score is not None else 0.0)
        )
        results.append({
            "topic": key,
            "total": stats["attempts"],
            "graded": stats["graded"],
            "correct": stats["correct"],
            "accuracy": accuracy if accuracy is not None else 0.0,
            "has_accuracy": accuracy is not None,
            "avg_score": avg_score,
            "strength_pct": strength_pct,
            "difficulties": sorted(stats["difficulties"]),
        })

    # Weakest first
    results.sort(key=lambda item: (item["strength_pct"], -item["total"]))
    return results


def build_recommendations(user, topic_performance: list[dict]) -> list[dict]:
    """Generate deterministic, data-backed recommendations from actual user activity."""
    recommendations = []

    weak_topics = [tp for tp in topic_performance if tp["strength_pct"] < 60.0]
    strong_topics = [tp for tp in topic_performance if tp["strength_pct"] >= 80.0]

    for tp in weak_topics[:3]:
        topic_label = tp["topic"].title()
        if tp["avg_score"] is not None and tp["avg_score"] < 6.0:
            action = f"Revise core concepts for {topic_label} with AI Tutor, then retry Easy/Medium questions."
            next_diff = "easy" if "medium" in tp["difficulties"] else "medium"
            target_url = f"/tutor?topic={tp['topic']}"
            cta = "Revise with AI Tutor"
        else:
            action = f"Practice more {topic_label} questions to raise accuracy above 75%."
            next_diff = "medium"
            target_url = f"/questions?topic={tp['topic']}"
            cta = "Practice topic"

        recommendations.append({
            "kind": "revise",
            "title": f"Strengthen {topic_label}",
            "reason": (
                f"Current accuracy: {tp['accuracy']}%"
                if tp["has_accuracy"]
                else f"Average score: {tp['avg_score']}/10"
            ),
            "next_difficulty": next_diff,
            "action": action,
            "url": target_url,
            "cta": cta,
        })

    for tp in strong_topics[:2]:
        topic_label = tp["topic"].title()
        if "hard" not in tp["difficulties"]:
            recommendations.append({
                "kind": "level_up",
                "title": f"Level up {topic_label} to Hard",
                "reason": f"Strong mastery ({tp['strength_pct']}%) on practiced questions.",
                "next_difficulty": "hard",
                "action": f"Challenge yourself with Hard questions or a timed Mock Interview in {topic_label}.",
                "url": f"/mock-interview?topic={tp['topic']}",
                "cta": "Try mock interview",
            })

    # Check if user has bookmarks or evaluations suggesting next steps
    recent_eval = AnswerEvaluation.objects.filter(user=user).order_by("-created_at").first()
    if recent_eval:
        suggested = parse_json_list(recent_eval.suggested_topics)
        if suggested:
            next_topic = str(suggested[0])
            recommendations.append({
                "kind": "follow_up",
                "title": f"Explore {next_topic}",
                "reason": f"Suggested after your Answer Evaluation on {recent_eval.topic}.",
                "next_difficulty": "medium",
                "action": f"Learn {next_topic} step by step or generate practice questions.",
                "url": f"/tutor?topic={next_topic}",
                "cta": "Open in AI Tutor",
            })

    if not recommendations:
        session_count = QuestionSession.objects.filter(user=user).count()
        interview_count = MockInterview.objects.filter(user=user, status="completed").count()
        if session_count == 0:
            recommendations.append({
                "kind": "start",
                "title": "Generate your first practice set",
                "reason": "No question sessions recorded yet.",
                "next_difficulty": "easy",
                "action": "Pick a core subject (e.g., Python, SQL, or Data Structures) to establish your baseline.",
                "url": "/questions",
                "cta": "Generate questions",
            })
        elif interview_count == 0:
            recommendations.append({
                "kind": "interview",
                "title": "Take a timed Mock Interview",
                "reason": "You have generated question sets, but haven't completed a timed interview yet.",
                "next_difficulty": "medium",
                "action": "Practice answering under a countdown timer and review technical correctness feedback.",
                "url": "/mock-interview",
                "cta": "Start mock interview",
            })

    return recommendations[:5]


def build_recent_activities(user, limit: int = 8) -> list[dict]:
    """Build a unified chronological feed of real learning activities from the DB."""
    activities = []

    for s in QuestionSession.objects.filter(user=user).order_by("-created_at")[:5]:
        count = len(parse_json_list(s.questions))
        activities.append({
            "type": "Quiz / Questions",
            "title": s.topic,
            "detail": f"{s.question_type.replace('-', ' ').title()} · {s.difficulty.title()} · {count} questions",
            "url": f"/session/{s.id}",
            "created_at": s.created_at,
        })

    for iv in MockInterview.objects.filter(user=user).order_by("-created_at")[:5]:
        score_text = f"Score {iv.overall_score}/10" if iv.overall_score is not None else iv.status.replace("_", " ").title()
        activities.append({
            "type": "Mock Interview",
            "title": iv.topic,
            "detail": f"{iv.experience_level.title()} · {iv.difficulty.title()} · {score_text}",
            "url": "/mock-interview",
            "created_at": iv.created_at,
        })

    for ev in AnswerEvaluation.objects.filter(user=user).order_by("-created_at")[:5]:
        activities.append({
            "type": "Answer Eval",
            "title": ev.topic,
            "detail": f"Score {ev.score}/10 · {ev.difficulty.title()}",
            "url": "/evaluator",
            "created_at": ev.created_at,
        })

    for ti in TutorInteraction.objects.filter(user=user).order_by("-created_at")[:5]:
        lang = "Hinglish" if ti.hinglish else "English"
        activities.append({
            "type": "AI Tutor",
            "title": ti.topic,
            "detail": f"{ti.level.title()} · {ti.mode.title()} ({lang})",
            "url": f"/tutor?topic={ti.topic}",
            "created_at": ti.created_at,
        })

    activities.sort(key=lambda x: x["created_at"], reverse=True)
    return activities[:limit]


def get_dashboard_summary(user) -> dict:
    """Compute real summary statistics, topic performance, activities, and recommendations."""
    all_sessions = list(QuestionSession.objects.filter(user=user).order_by("-created_at"))
    recent_sessions = []
    total_questions = 0
    unique_topics = set()

    for idx, s in enumerate(all_sessions):
        qs_list = parse_json_list(s.questions)
        total_questions += len(qs_list)
        unique_topics.add(s.topic.strip().lower())
        if idx < 8:
            recent_sessions.append({
                "id": s.id,
                "topic": s.topic,
                "question_type": s.question_type,
                "difficulty": s.difficulty,
                "questions": qs_list,
                "created_at": s.created_at.isoformat() if s.created_at else "",
            })

    all_interviews = list(MockInterview.objects.filter(user=user).order_by("-created_at"))
    completed_interviews = [iv for iv in all_interviews if iv.status == "completed"]
    recent_interviews = []
    for iv in all_interviews[:6]:
        recent_interviews.append({
            "id": iv.id,
            "topic": iv.topic,
            "difficulty": iv.difficulty,
            "experience_level": iv.experience_level,
            "question_type": iv.question_type,
            "status": iv.status,
            "overall_score": iv.overall_score,
            "num_questions": len(parse_json_list(iv.items)),
            "created_at": iv.created_at.isoformat() if iv.created_at else "",
        })

    attempts = PracticeAttempt.objects.filter(user=user)
    total_attempts = attempts.count()
    graded_attempts = attempts.filter(is_correct__isnull=False)
    graded_count = graded_attempts.count()
    correct_count = graded_attempts.filter(is_correct=True).count()
    accuracy = round(correct_count / graded_count * 100, 1) if graded_count > 0 else 0.0

    scored_attempts = [float(a.score) for a in attempts if a.score is not None]
    avg_quiz_score = round(sum(scored_attempts) / len(scored_attempts), 1) if scored_attempts else None

    bookmark_count = Bookmark.objects.filter(user=user).count()
    notes_count = LearningNote.objects.filter(user=user).count()

    topic_performance = build_topic_performance(user)
    weak_topics = [tp for tp in topic_performance if tp["strength_pct"] < 60.0]
    strong_topics = [tp for tp in topic_performance if tp["strength_pct"] >= 80.0]
    recommendations = build_recommendations(user, topic_performance)
    recent_activities = build_recent_activities(user)

    return {
        "sessions": recent_sessions,
        "total_sessions": len(all_sessions),
        "interviews": recent_interviews,
        "completed_interviews_count": len(completed_interviews),
        "total_questions": total_questions,
        "topics": len(unique_topics),
        "total_attempts": total_attempts,
        "accuracy": accuracy,
        "avg_quiz_score": avg_quiz_score,
        "bookmark_count": bookmark_count,
        "notes_count": notes_count,
        "topic_performance": topic_performance,
        "weak_topics": weak_topics,
        "strong_topics": strong_topics,
        "recommendations": recommendations,
        "recent_activities": recent_activities,
    }


def get_chart_stats(user) -> dict:
    """Return JSON-serializable chart metrics from actual DB records."""
    attempts = PracticeAttempt.objects.filter(user=user)

    by_topic = {}
    for a in attempts:
        t = a.topic.lower()
        if t not in by_topic:
            by_topic[t] = {"total": 0, "correct": 0}
        by_topic[t]["total"] += 1
        if a.is_correct:
            by_topic[t]["correct"] += 1

    by_diff = {}
    for a in attempts:
        d = a.difficulty
        if d not in by_diff:
            by_diff[d] = {"total": 0, "correct": 0}
        by_diff[d]["total"] += 1
        if a.is_correct:
            by_diff[d]["correct"] += 1

    interviews = MockInterview.objects.filter(
        user=user, status="completed"
    ).order_by("completed_at")
    score_trend = [
        {
            "date": iv.completed_at.isoformat() if iv.completed_at else "",
            "score": iv.overall_score,
            "topic": iv.topic,
        }
        for iv in interviews
        if iv.overall_score is not None
    ]

    eval_trend = [
        {
            "date": ev.created_at.isoformat() if ev.created_at else "",
            "score": ev.score,
            "topic": ev.topic,
        }
        for ev in AnswerEvaluation.objects.filter(user=user).order_by("created_at")[:20]
    ]

    return {
        "by_topic": by_topic,
        "by_difficulty": by_diff,
        "score_trend": score_trend,
        "eval_trend": eval_trend,
    }

