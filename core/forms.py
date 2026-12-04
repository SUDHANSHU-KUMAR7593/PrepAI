"""Django forms for PrepAI input validation."""

from django import forms

from services.ai_service import DIFFICULTIES, QUESTION_TYPES, TUTOR_LEVELS, TUTOR_MODES


class SignUpForm(forms.Form):
    full_name = forms.CharField(max_length=255, required=False)
    email = forms.EmailField(max_length=255)
    password = forms.CharField(min_length=6, max_length=128)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()

    def clean_full_name(self):
        return self.cleaned_data.get("full_name", "").strip()


class SignInForm(forms.Form):
    email = forms.EmailField(max_length=255)
    password = forms.CharField(min_length=1, max_length=128)

    def clean_email(self):
        return self.cleaned_data["email"].strip().lower()


class ProfileForm(forms.Form):
    full_name = forms.CharField(max_length=255, required=False)
    target_role = forms.CharField(max_length=255, required=False)

    def clean_full_name(self):
        return self.cleaned_data.get("full_name", "").strip()

    def clean_target_role(self):
        return self.cleaned_data.get("target_role", "").strip()


class QuestionGeneratorForm(forms.Form):
    topic = forms.CharField(max_length=255)
    question_type = forms.ChoiceField(
        choices=[(x, x) for x in sorted(QUESTION_TYPES)],
        required=False,
    )
    difficulty = forms.ChoiceField(
        choices=[(x, x) for x in sorted(DIFFICULTIES)],
        required=False,
    )
    count = forms.IntegerField(min_value=1, max_value=10, required=False)

    def clean_topic(self):
        topic = self.cleaned_data["topic"].strip()
        if not topic:
            raise forms.ValidationError("Topic is required.")
        return topic


class LearningNoteForm(forms.Form):
    title = forms.CharField(max_length=255)
    topic = forms.CharField(max_length=255, required=False)
    content = forms.CharField(max_length=15000)

    def clean_title(self):
        title = self.cleaned_data["title"].strip()
        if not title:
            raise forms.ValidationError("Note title is required.")
        return title

    def clean_topic(self):
        return self.cleaned_data.get("topic", "").strip()

    def clean_content(self):
        content = self.cleaned_data["content"].strip()
        if not content:
            raise forms.ValidationError("Note content is required.")
        return content


class TutorForm(forms.Form):
    topic = forms.CharField(max_length=500)
    level = forms.ChoiceField(choices=[(x, x) for x in sorted(TUTOR_LEVELS)], required=False)
    mode = forms.ChoiceField(choices=[(x, x) for x in sorted(TUTOR_MODES)], required=False)
    hinglish = forms.BooleanField(required=False)
    follow_up = forms.CharField(max_length=800, required=False)

    def clean_topic(self):
        return self.cleaned_data["topic"].strip()


class EvaluatorForm(forms.Form):
    topic = forms.CharField(max_length=255, required=False)
    difficulty = forms.ChoiceField(choices=[(x, x) for x in sorted(DIFFICULTIES)], required=False)
    question_text = forms.CharField(max_length=1000)
    user_answer = forms.CharField(max_length=5000)

    def clean_topic(self):
        return self.cleaned_data.get("topic", "").strip() or "General Technical"

    def clean_question_text(self):
        return self.cleaned_data["question_text"].strip()

    def clean_user_answer(self):
        return self.cleaned_data["user_answer"].strip()

