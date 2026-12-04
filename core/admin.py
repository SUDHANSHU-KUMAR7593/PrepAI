"""Django admin registration for PrepAI models."""

from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin

from .models import (
    AnswerEvaluation,
    Bookmark,
    LearningNote,
    MockInterview,
    PracticeAttempt,
    QuestionSession,
    TutorInteraction,
    User,
)


@admin.register(User)
class UserAdmin(BaseUserAdmin):
    list_display = ("email", "full_name", "target_role", "is_staff", "created_at")
    list_filter = ("is_staff", "is_superuser", "is_active")
    search_fields = ("email", "full_name", "target_role")
    ordering = ("-created_at",)
    readonly_fields = ("id", "created_at", "updated_at", "last_login")
    fieldsets = (
        (None, {"fields": ("id", "email", "password")}),
        ("Profile", {"fields": ("full_name", "target_role")}),
        ("Permissions", {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")}),
        ("Dates", {"fields": ("last_login", "created_at", "updated_at")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "full_name", "password1", "password2")}),
    )


@admin.register(QuestionSession)
class QuestionSessionAdmin(admin.ModelAdmin):
    list_display = ("topic", "user", "question_type", "difficulty", "created_at")
    list_filter = ("question_type", "difficulty")
    search_fields = ("topic", "user__email")
    readonly_fields = ("id", "created_at")


@admin.register(MockInterview)
class MockInterviewAdmin(admin.ModelAdmin):
    list_display = (
        "topic",
        "user",
        "experience_level",
        "question_type",
        "difficulty",
        "status",
        "overall_score",
        "created_at",
    )
    list_filter = ("status", "experience_level", "question_type", "difficulty")
    search_fields = ("topic", "role", "user__email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(Bookmark)
class BookmarkAdmin(admin.ModelAdmin):
    list_display = ("user", "session", "question_index", "created_at")
    search_fields = ("user__email", "session__topic")
    readonly_fields = ("id", "created_at")


@admin.register(PracticeAttempt)
class PracticeAttemptAdmin(admin.ModelAdmin):
    list_display = ("topic", "user", "question_type", "difficulty", "is_correct", "score", "created_at")
    list_filter = ("question_type", "difficulty", "is_correct")
    search_fields = ("topic", "question_text", "user__email")
    readonly_fields = ("id", "created_at")


@admin.register(LearningNote)
class LearningNoteAdmin(admin.ModelAdmin):
    list_display = ("title", "topic", "user", "source_type", "hinglish", "updated_at")
    list_filter = ("source_type", "hinglish")
    search_fields = ("title", "topic", "user__email")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(AnswerEvaluation)
class AnswerEvaluationAdmin(admin.ModelAdmin):
    list_display = ("topic", "user", "difficulty", "score", "created_at")
    list_filter = ("difficulty",)
    search_fields = ("topic", "question_text", "user__email")
    readonly_fields = ("id", "created_at")


@admin.register(TutorInteraction)
class TutorInteractionAdmin(admin.ModelAdmin):
    list_display = ("topic", "user", "level", "mode", "hinglish", "created_at")
    list_filter = ("level", "mode", "hinglish")
    search_fields = ("topic", "user__email")
    readonly_fields = ("id", "created_at")
