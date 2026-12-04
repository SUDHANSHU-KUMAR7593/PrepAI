"""My Learning (personal revision notes and bookmarked questions) views."""

import json

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db.models import Q
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_GET, require_http_methods, require_POST

from core.forms import LearningNoteForm
from core.models import Bookmark, LearningNote, QuestionSession
from .helpers import clamp_int, parse_json_body


def _build_bookmark_items(user, search: str = ""):
    bms = Bookmark.objects.filter(user=user).select_related("session").order_by("-created_at")
    items = []
    for bm in bms:
        qs = bm.session
        if not qs:
            continue
        try:
            questions_data = json.loads(qs.questions)
        except (json.JSONDecodeError, TypeError):
            continue
        if bm.question_index < len(questions_data):
            q_obj = questions_data[bm.question_index]
            q_str = q_obj.get("question", "") if isinstance(q_obj, dict) else str(q_obj)
            if search and search.lower() not in qs.topic.lower() and search.lower() not in q_str.lower():
                continue
            items.append({
                "bookmark_id": bm.id,
                "session_id": bm.session_id,
                "question_index": bm.question_index,
                "topic": qs.topic,
                "question_type": qs.question_type,
                "difficulty": qs.difficulty,
                "question": q_obj,
                "note": bm.note or "",
                "created_at": bm.created_at.isoformat() if bm.created_at else "",
            })
    return items


@login_required
@require_http_methods(["GET", "POST"])
def learning(request):
    if request.method == "POST":
        note_id = request.POST.get("note_id", "").strip()
        form = LearningNoteForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Please provide both a title and note content.")
        else:
            if note_id:
                note = get_object_or_404(LearningNote, id=note_id, user=request.user)
                note.title = form.cleaned_data["title"]
                note.topic = form.cleaned_data["topic"]
                note.content = form.cleaned_data["content"]
                note.save(update_fields=["title", "topic", "content", "updated_at"])
                messages.success(request, "Revision note updated.")
            else:
                LearningNote.objects.create(
                    user=request.user,
                    title=form.cleaned_data["title"],
                    topic=form.cleaned_data["topic"],
                    content=form.cleaned_data["content"],
                    source_type="manual",
                )
                messages.success(request, "Revision note saved.")
        return redirect("learning")

    search = request.GET.get("search", "").strip()
    notes_qs = LearningNote.objects.filter(user=request.user)
    if search:
        notes_qs = notes_qs.filter(
            Q(title__icontains=search) | Q(topic__icontains=search) | Q(content__icontains=search)
        )
    notes = notes_qs.order_by("-updated_at")
    bookmark_items = _build_bookmark_items(request.user, search=search)

    return render(
        request,
        "learning.html",
        {
            "notes": notes,
            "bookmark_items": bookmark_items,
            "search": search,
        },
    )


@login_required
@require_POST
def note_delete(request, note_id):
    note = get_object_or_404(LearningNote, id=note_id, user=request.user)
    note.delete()
    messages.success(request, "Note deleted.")
    return redirect("learning")


@login_required
@require_POST
def api_toggle_bookmark(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    session_id = str(data.get("sessionId", ""))
    question_index = clamp_int(data.get("questionIndex"), 0, 100, 0)

    qs = QuestionSession.objects.filter(id=session_id, user=request.user).first()
    if not qs:
        return JsonResponse({"error": "Session not found"}, status=404)

    existing = Bookmark.objects.filter(
        user=request.user,
        session=qs,
        question_index=question_index,
    ).first()

    if existing:
        existing.delete()
        return JsonResponse({"bookmarked": False})

    Bookmark.objects.create(
        user=request.user,
        session=qs,
        question_index=question_index,
    )
    return JsonResponse({"bookmarked": True})


@login_required
@require_POST
def api_save_bookmark_note(request):
    data, err = parse_json_body(request)
    if err is not None:
        return err

    bookmark_id = str(data.get("bookmarkId", "")).strip()
    note_text = str(data.get("note", "")).strip()[:5000]
    bm = Bookmark.objects.filter(id=bookmark_id, user=request.user).first()
    if not bm:
        return JsonResponse({"error": "Bookmark not found"}, status=404)

    bm.note = note_text
    bm.save(update_fields=["note"])
    return JsonResponse({"success": True, "note": bm.note})


@login_required
@require_GET
def bookmarks(request):
    items = _build_bookmark_items(request.user)
    return render(request, "bookmarks.html", {"items": items})

