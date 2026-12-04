"""Django ORM models for PrepAI — MySQL and SQLite compatible."""

import uuid

from django.conf import settings
from django.contrib.auth.models import (
    AbstractBaseUser,
    BaseUserManager,
    PermissionsMixin,
)
from django.db import models
from django.utils import timezone


def _uuid():
    return str(uuid.uuid4())


class UserManager(BaseUserManager):
    """Custom manager using email as the unique identifier."""

    def create_user(self, email: str, password: str | None = None, **extra_fields):
        if not email:
            raise ValueError("Users must have an email address")
        email = self.normalize_email(email).strip().lower()
        user = self.model(email=email, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email: str, password: str | None = None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        if extra_fields.get("is_staff") is not True:
            raise ValueError("Superuser must have is_staff=True.")
        if extra_fields.get("is_superuser") is not True:
            raise ValueError("Superuser must have is_superuser=True.")
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    """Application user account."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    email = models.EmailField(max_length=255, unique=True, db_index=True)
    password = models.CharField(max_length=512)
    full_name = models.CharField(max_length=255, blank=True, default="")
    target_role = models.CharField(max_length=255, blank=True, default="")
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        ordering = ["-created_at"]

    def check_password(self, raw_password):
        """Support Django hashes and legacy Werkzeug hashes seamlessly."""
        if self.password and self.password.startswith(("scrypt:", "pbkdf2:")):
            try:
                from werkzeug.security import check_password_hash

                if check_password_hash(self.password, raw_password):
                    self.set_password(raw_password)
                    self.save(update_fields=["password"])
                    return True
                return False
            except ImportError:
                return False
        return super().check_password(raw_password)

    def __str__(self):
        return self.email

    def __repr__(self):
        return f"<User {self.email}>"


class QuestionSession(models.Model):
    """Stores AI-generated question sets."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="question_sessions",
    )
    topic = models.CharField(max_length=255, db_index=True)
    question_type = models.CharField(max_length=50, db_index=True)
    difficulty = models.CharField(max_length=20, db_index=True)
    questions = models.TextField()  # JSON blob
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_qs_user_created"),
        ]

    def __str__(self):
        return f"{self.topic} ({self.question_type})"

    def __repr__(self):
        return f"<QuestionSession {self.topic}>"


class MockInterview(models.Model):
    """Timed mock or voice interview session."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="mock_interviews",
    )
    topic = models.CharField(max_length=255, db_index=True)
    role = models.CharField(max_length=255, null=True, blank=True)
    experience_level = models.CharField(max_length=30, default="fresher")
    difficulty = models.CharField(max_length=20)
    question_type = models.CharField(max_length=50)
    seconds_per_question = models.IntegerField(default=120)
    items = models.TextField()  # JSON blob
    overall_score = models.FloatField(null=True, blank=True)
    status = models.CharField(max_length=20, default="in_progress")
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_mi_user_created"),
        ]

    def __str__(self):
        return f"{self.topic} [{self.status}]"

    def __repr__(self):
        return f"<MockInterview {self.topic} [{self.status}]>"


class Bookmark(models.Model):
    """User bookmark for an individual question within a session."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    session = models.ForeignKey(
        QuestionSession,
        on_delete=models.CASCADE,
        related_name="bookmarks",
    )
    question_index = models.IntegerField()
    note = models.TextField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "session"], name="ix_bm_user_session"),
        ]

    def __str__(self):
        return f"Bookmark({self.session_id}, q={self.question_index})"

    def __repr__(self):
        return f"<Bookmark session={self.session_id} q={self.question_index}>"


class PracticeAttempt(models.Model):
    """Tracks individual question practice attempts."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="practice_attempts",
    )
    session = models.ForeignKey(
        QuestionSession,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="practice_attempts",
    )
    topic = models.CharField(max_length=255)
    question_type = models.CharField(max_length=50)
    difficulty = models.CharField(max_length=20)
    question_text = models.TextField()
    user_answer = models.TextField(null=True, blank=True)
    correct_answer = models.TextField(null=True, blank=True)
    is_correct = models.BooleanField(null=True, blank=True)
    score = models.FloatField(null=True, blank=True)
    time_taken_seconds = models.IntegerField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "topic"], name="ix_pa_user_topic"),
            models.Index(fields=["user", "created_at"], name="ix_pa_user_created"),
        ]

    def __str__(self):
        return f"PracticeAttempt({self.topic})"

    def __repr__(self):
        return f"<PracticeAttempt {self.topic}>"


class LearningNote(models.Model):
    """Saved AI explanations and personal revision notes."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="learning_notes",
    )
    title = models.CharField(max_length=255)
    topic = models.CharField(max_length=255, blank=True, default="", db_index=True)
    content = models.TextField()
    source_type = models.CharField(max_length=30, default="manual")
    hinglish = models.BooleanField(default=False)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_ln_user_created"),
        ]

    def __str__(self):
        return f"{self.title} ({self.source_type})"


class AnswerEvaluation(models.Model):
    """Standalone AI Answer Evaluator submissions and structured feedback."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="answer_evaluations",
    )
    topic = models.CharField(max_length=255, db_index=True)
    difficulty = models.CharField(max_length=20, default="medium")
    question_text = models.TextField()
    user_answer = models.TextField()
    score = models.FloatField(default=0.0)
    correctness_assessment = models.TextField()
    missing_concepts = models.TextField(default="[]")  # JSON list
    technical_improvements = models.TextField(default="[]")  # JSON list
    sample_answer = models.TextField(default="")
    suggested_topics = models.TextField(default="[]")  # JSON list
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_ae_user_created"),
        ]

    def __str__(self):
        return f"Eval({self.topic}: {self.score}/10)"


class TutorInteraction(models.Model):
    """Stores recent AI Learning Assistant explanations for history and activity tracking."""

    id = models.CharField(max_length=36, primary_key=True, default=_uuid, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="tutor_interactions",
    )
    topic = models.CharField(max_length=255, db_index=True)
    level = models.CharField(max_length=20, default="beginner")
    mode = models.CharField(max_length=20, default="explain")
    hinglish = models.BooleanField(default=False)
    follow_up = models.TextField(blank=True, default="")
    response_json = models.TextField()
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["user", "created_at"], name="ix_ti_user_created"),
        ]

    def __str__(self):
        return f"Tutor({self.topic} [{self.level}])"
