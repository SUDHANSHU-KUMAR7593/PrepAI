"""Centralized Google Gemini AI service for PrepAI."""

import json
import logging
import time

import requests

logger = logging.getLogger(__name__)

# ── Shared Domain Constants ──────────────────────────────────────────────

QUESTION_TYPES = {
    "technical",
    "behavioral",
    "hr",
    "system-design",
    "mcq",
    "coding",
    "conceptual",
    "scenario",
}
DIFFICULTIES = {"easy", "medium", "hard"}
EXPERIENCE_LEVELS = {"fresher", "mid", "senior"}
TUTOR_LEVELS = {"beginner", "intermediate", "advanced"}
TUTOR_MODES = {"explain", "summary", "debug", "followup"}


class AIServiceError(Exception):
    """Raised when the AI service fails or returns unusable output."""

    def __init__(self, message: str, status_code: int = 400):
        super().__init__(message)
        self.status_code = status_code


def clamp_score(value, lo: float = 0.0, hi: float = 10.0) -> float:
    """Clamp a numeric score safely to [lo, hi]."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        number = 0.0
    return round(max(lo, min(hi, number)), 1)


def _normalize_schema(schema):
    """Ensure all OpenAPI type values are uppercase for Google Gemini API."""
    if isinstance(schema, dict):
        normalized = {}
        for key, value in schema.items():
            if key == "type" and isinstance(value, str):
                normalized[key] = value.upper()
            else:
                normalized[key] = _normalize_schema(value)
        return normalized
    if isinstance(schema, list):
        return [_normalize_schema(item) for item in schema]
    return schema


def _clean_text(value: str, max_length: int = 2000) -> str:
    """Normalize and bound user-supplied text before sending to Gemini."""
    return " ".join(str(value or "").strip().split())[:max_length]


class AIService:
    """Wrapper around the Google Gemini generateContent REST API."""

    BASE_URL = "https://generativelanguage.googleapis.com/v1beta/models"
    DEFAULT_MODEL = "gemini-3.1-flash-lite"
    REQUEST_TIMEOUT = 60
    MAX_RETRIES = 2
    RETRYABLE_STATUS_CODES = {429, 502, 503, 504}

    def __init__(self, api_key: str, model: str = DEFAULT_MODEL):
        if not api_key or not str(api_key).strip():
            raise AIServiceError(
                "AI_API_KEY is not set. Add your Google Gemini API key to .env and restart.",
                status_code=400,
            )
        self.api_key = str(api_key).strip()
        self.model = str(model).strip() if model else self.DEFAULT_MODEL

    # ── Low-level HTTP transport ─────────────────────────────────────────

    def _call(self, contents: list, system_instruction: str, response_schema: dict) -> dict:
        """POST to Gemini generateContent with structured JSON output and bounded retries."""
        url = f"{self.BASE_URL}/{self.model}:generateContent"
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": self.api_key,
        }
        payload = {
            "systemInstruction": {"parts": [{"text": system_instruction}]},
            "contents": contents,
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseSchema": _normalize_schema(response_schema),
                "temperature": 0.65,
            },
        }

        last_resp = None
        for attempt in range(self.MAX_RETRIES + 1):
            try:
                resp = requests.post(
                    url,
                    headers=headers,
                    json=payload,
                    timeout=self.REQUEST_TIMEOUT,
                )
            except requests.Timeout:
                if attempt < self.MAX_RETRIES:
                    time.sleep(0.6 * (attempt + 1))
                    continue
                raise AIServiceError("AI request timed out. Please try again.", status_code=504)
            except requests.ConnectionError:
                raise AIServiceError(
                    "Could not connect to Gemini API. Check your network connection.",
                    status_code=502,
                )

            if resp.ok:
                return resp.json()

            last_resp = resp
            if resp.status_code in self.RETRYABLE_STATUS_CODES and attempt < self.MAX_RETRIES:
                time.sleep(0.8 * (attempt + 1))
                continue
            break

        return self._raise_api_error(last_resp)

    def _raise_api_error(self, resp):
        """Translate Gemini HTTP errors into clear, actionable AIServiceError instances."""
        error_data = {}
        try:
            error_data = resp.json().get("error", {})
        except Exception:
            pass

        error_msg = error_data.get("message", "")
        details = error_data.get("details", [])
        reasons = [d.get("reason") for d in details if isinstance(d, dict)]

        logger.error("Gemini API error %d: %s", resp.status_code, resp.text[:500])

        if "API_KEY_INVALID" in reasons or "API key not valid" in error_msg:
            if self.api_key.startswith("gsk_"):
                raise AIServiceError(
                    "Invalid Gemini API key: The configured key starts with 'gsk_', which is a Groq key format. "
                    "PrepAI uses Google Gemini API. Please set a valid Google Gemini API key (starts with 'AIzaSy...') in .env (AI_API_KEY).",
                    status_code=400,
                )
            raise AIServiceError(
                "Invalid Google Gemini API key. Please check AI_API_KEY in your .env file.",
                status_code=400,
            )

        if resp.status_code == 403:
            raise AIServiceError(
                "Gemini API permission denied: Your API key does not have access to this resource or region.",
                status_code=403,
            )
        if resp.status_code == 404:
            raise AIServiceError(
                f"Gemini model '{self.model}' was not found. Please set a valid model in .env (AI_MODEL).",
                status_code=404,
            )
        if resp.status_code == 429:
            raise AIServiceError(
                "Gemini API rate limit reached. Please wait a moment and try again.",
                status_code=429,
            )
        if error_msg:
            raise AIServiceError(
                f"Gemini API error ({resp.status_code}): {error_msg}",
                status_code=resp.status_code,
            )
        raise AIServiceError(
            f"AI request failed (HTTP {resp.status_code}). Please try again.",
            status_code=resp.status_code,
        )

    @staticmethod
    def _parse(payload: dict):
        """Extract and parse JSON text from a Gemini response."""
        try:
            text = payload["candidates"][0]["content"]["parts"][0]["text"]
            return json.loads(text)
        except (TypeError, KeyError, IndexError, json.JSONDecodeError) as exc:
            logger.warning("Failed to parse Gemini response: %s", exc)
            return None

    # ── B. Question Generation ───────────────────────────────────────────

    def generate_questions(
        self, topic: str, question_type: str = "technical", difficulty: str = "medium", count: int = 5
    ) -> list[dict]:
        """Route question generation by question_type."""
        if question_type == "mcq":
            return self.generate_mcq_questions(topic, difficulty, count)
        if question_type == "coding":
            return self.generate_coding_questions(topic, difficulty, count)
        if question_type == "scenario":
            return self.generate_scenario_questions(topic, difficulty, count)
        return self.generate_questions_with_answers(topic, question_type, difficulty, count)

    def generate_questions_with_answers(
        self, topic: str, question_type: str, difficulty: str, count: int
    ) -> list[dict]:
        """Generate technical, behavioral, HR, conceptual, or system-design questions with model answers."""
        clean_topic = _clean_text(topic, 200)
        if not clean_topic:
            raise AIServiceError("Topic is required.", status_code=400)

        system = (
            "You are an expert technical interviewer and educator. Generate distinct, realistic, "
            "non-repetitive interview questions with concise model answers and clear explanations. "
            "Respond only with valid JSON matching the schema."
        )
        prompt = (
            f'Generate {count} distinct {difficulty} {question_type} interview questions about: "{clean_topic}". '
            "Avoid overlapping or repetitive questions and progress from foundational to deeper concepts. "
            "For each item provide:\n"
            "- question: clear, specific interview question\n"
            "- answer: concise model answer in 3-5 sentences\n"
            "- explanation: brief breakdown of why this answer is strong and key concepts tested"
        )
        schema = {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "answer": {"type": "string"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "answer", "explanation"],
                    },
                }
            },
            "required": ["questions"],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed.get("questions"), list) or not parsed["questions"]:
            raise AIServiceError("AI did not return valid questions. Please try again.")

        validated = []
        seen = set()
        for q in parsed["questions"]:
            if isinstance(q, dict) and q.get("question") and q.get("answer"):
                q_text = str(q["question"]).strip()
                if q_text.lower() in seen:
                    continue
                seen.add(q_text.lower())
                validated.append({
                    "question": q_text,
                    "answer": str(q["answer"]).strip(),
                    "explanation": str(q.get("explanation", "")).strip(),
                })
        if not validated:
            raise AIServiceError("AI response contained no valid questions.")
        return validated

    def generate_mcq_questions(self, topic: str, difficulty: str, count: int) -> list[dict]:
        """Generate multiple-choice questions with 4 options, correct answer, and explanation."""
        clean_topic = _clean_text(topic, 200)
        if not clean_topic:
            raise AIServiceError("Topic is required.", status_code=400)

        system = (
            "You are an expert technical assessment designer. Generate distinct multiple-choice "
            "questions with 4 plausible options labeled A, B, C, D and exactly one correct answer. "
            "Always respond with valid JSON matching the schema."
        )
        prompt = (
            f'Generate {count} distinct {difficulty} multiple-choice questions about: "{clean_topic}". '
            "Avoid repeating the same subtopic across questions and explain why the correct option is right."
        )
        schema = {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "options": {
                                "type": "object",
                                "properties": {
                                    "A": {"type": "string"},
                                    "B": {"type": "string"},
                                    "C": {"type": "string"},
                                    "D": {"type": "string"},
                                },
                                "required": ["A", "B", "C", "D"],
                            },
                            "correct_answer": {"type": "string"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "options", "correct_answer", "explanation"],
                    },
                }
            },
            "required": ["questions"],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed.get("questions"), list) or not parsed["questions"]:
            raise AIServiceError("AI did not return valid MCQ questions.")

        validated = []
        seen = set()
        for q in parsed["questions"]:
            if (
                isinstance(q, dict)
                and q.get("question")
                and isinstance(q.get("options"), dict)
                and q.get("correct_answer") in ("A", "B", "C", "D")
            ):
                q_text = str(q["question"]).strip()
                if q_text.lower() in seen:
                    continue
                seen.add(q_text.lower())
                opts = q["options"]
                if all(k in opts and str(opts[k]).strip() for k in ("A", "B", "C", "D")):
                    validated.append({
                        "question": q_text,
                        "options": {k: str(opts[k]).strip() for k in ("A", "B", "C", "D")},
                        "correct_answer": q["correct_answer"],
                        "explanation": str(q.get("explanation", "")).strip(),
                    })
        if not validated:
            raise AIServiceError("AI response contained no valid MCQ questions.")
        return validated

    def generate_coding_questions(self, topic: str, difficulty: str, count: int) -> list[dict]:
        """Generate coding interview problems with constraints, examples, complexity, hint, and solution."""
        clean_topic = _clean_text(topic, 200)
        if not clean_topic:
            raise AIServiceError("Topic is required.", status_code=400)

        system = (
            "You are an expert coding interview designer. Generate distinct coding problems with "
            "clear problem statements, constraints, examples, expected complexity, hints, and solutions. "
            "Always respond with valid JSON matching the schema."
        )
        prompt = (
            f'Generate {count} distinct {difficulty} coding interview questions about: "{clean_topic}". '
            "Include problem statement, constraints, example input/output, expected time/space complexity, "
            "a hint, a clean reference solution, and a concise explanation."
        )
        schema = {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "constraints": {"type": "string"},
                            "example": {"type": "string"},
                            "expected_complexity": {"type": "string"},
                            "hint": {"type": "string"},
                            "solution": {"type": "string"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "constraints", "example", "solution"],
                    },
                }
            },
            "required": ["questions"],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed.get("questions"), list) or not parsed["questions"]:
            raise AIServiceError("AI did not return valid coding questions.")

        validated = []
        for q in parsed["questions"]:
            if isinstance(q, dict) and q.get("question") and q.get("solution"):
                validated.append({
                    "question": str(q["question"]).strip(),
                    "constraints": str(q.get("constraints", "")).strip(),
                    "example": str(q.get("example", "")).strip(),
                    "expected_complexity": str(q.get("expected_complexity", "")).strip(),
                    "hint": str(q.get("hint", "")).strip(),
                    "solution": str(q["solution"]).strip(),
                    "explanation": str(q.get("explanation", "")).strip(),
                })
        if not validated:
            raise AIServiceError("AI response contained no valid coding questions.")
        return validated

    def generate_scenario_questions(self, topic: str, difficulty: str, count: int) -> list[dict]:
        """Generate realistic scenario-based problem-solving questions."""
        clean_topic = _clean_text(topic, 200)
        if not clean_topic:
            raise AIServiceError("Topic is required.", status_code=400)

        system = (
            "You are a senior engineering mentor creating practical scenario-based questions. "
            "Each scenario must present a realistic engineering or workplace situation requiring "
            "diagnosis, trade-off analysis, and decision making. Respond only with valid JSON."
        )
        prompt = (
            f'Generate {count} distinct {difficulty} scenario-based interview questions about: "{clean_topic}". '
            "For each, provide the scenario question, a clear ideal response/answer, and an explanation "
            "covering trade-offs and key principles."
        )
        schema = {
            "type": "object",
            "properties": {
                "questions": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "question": {"type": "string"},
                            "answer": {"type": "string"},
                            "explanation": {"type": "string"},
                        },
                        "required": ["question", "answer", "explanation"],
                    },
                }
            },
            "required": ["questions"],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed.get("questions"), list) or not parsed["questions"]:
            raise AIServiceError("AI did not return valid scenario questions.")

        validated = []
        for q in parsed["questions"]:
            if isinstance(q, dict) and q.get("question") and q.get("answer"):
                validated.append({
                    "question": str(q["question"]).strip(),
                    "answer": str(q["answer"]).strip(),
                    "explanation": str(q.get("explanation", "")).strip(),
                })
        if not validated:
            raise AIServiceError("AI response contained no valid scenario questions.")
        return validated

    # ── C. Mock Interview ────────────────────────────────────────────────

    def generate_interview_questions(
        self,
        topic: str,
        role: str | None = None,
        question_type: str = "technical",
        difficulty: str = "medium",
        count: int = 5,
        experience_level: str = "fresher",
    ) -> list[str]:
        """Generate progressive plain-text interview questions for mock interview mode."""
        clean_topic = _clean_text(topic, 200)
        if not clean_topic:
            raise AIServiceError("Topic is required.", status_code=400)

        role_text = f" for a {_clean_text(role, 100)} role" if role else ""
        exp_map = {
            "fresher": "entry-level / fresher (0-1 years experience)",
            "mid": "mid-level (2-5 years experience)",
            "senior": "senior-level (5+ years experience)",
        }
        exp_text = exp_map.get(experience_level, exp_map["fresher"])

        system = "You are a senior technical interviewer. Return a clean, progressive list of unique interview questions."
        prompt = (
            f'Create {count} distinct {difficulty} {question_type} interview questions{role_text} '
            f'tailored for a {exp_text} candidate on: "{clean_topic}". '
            "Order them logically from warm-up to deeper problem-solving."
        )
        schema = {
            "type": "object",
            "properties": {
                "questions": {"type": "array", "items": {"type": "string"}}
            },
            "required": ["questions"],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed.get("questions"), list) or not parsed["questions"]:
            raise AIServiceError("AI did not return valid interview questions.")
        cleaned = [str(q).strip() for q in parsed["questions"] if str(q).strip()]
        if not cleaned:
            raise AIServiceError("AI did not return valid interview questions.")
        return cleaned

    def evaluate_answer(
        self,
        topic: str,
        difficulty: str,
        question_type: str,
        seconds_per_question: int,
        question: str,
        answer: str,
        time_taken: int,
        experience_level: str = "fresher",
    ) -> dict:
        """Evaluate a mock interview response across technical correctness, clarity, and completeness."""
        system = (
            "You are a constructive technical interviewer evaluating a practice response. "
            "Score the answer honestly on technical correctness/relevance, clarity, and completeness "
            "(each 0-10). Provide specific strengths, weaknesses/improvements, and a clear model answer. "
            "Keep feedback educational — AI scoring is guidance, not a substitute for an actual recruiter."
        )
        user_prompt = (
            f"Topic: {_clean_text(topic, 200)}\n"
            f"Experience Level: {experience_level}\n"
            f"Difficulty: {difficulty}\n"
            f"Type: {question_type}\n\n"
            f"Question: {_clean_text(question, 1000)}\n\n"
            f'Candidate Answer:\n"""{_clean_text(answer, 5000) or "(no answer provided)"}"""\n\n'
            f"Time taken: {time_taken}s of {seconds_per_question}s allowed."
        )
        schema = {
            "type": "object",
            "properties": {
                "score": {"type": "number"},
                "clarity": {"type": "number"},
                "relevance": {"type": "number"},
                "conciseness": {"type": "number"},
                "clarity_note": {"type": "string"},
                "relevance_note": {"type": "string"},
                "conciseness_note": {"type": "string"},
                "strengths": {"type": "string"},
                "improvements": {"type": "string"},
                "ideal_answer": {"type": "string"},
            },
            "required": [
                "score",
                "clarity",
                "relevance",
                "conciseness",
                "clarity_note",
                "relevance_note",
                "conciseness_note",
                "strengths",
                "improvements",
                "ideal_answer",
            ],
        }
        raw = self._call([{"role": "user", "parts": [{"text": user_prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed, dict):
            raise AIServiceError("AI did not return valid feedback.")
        return parsed

    # ── A. AI Learning Assistant (Tutor) ─────────────────────────────────

    def explain_concept(
        self,
        topic: str,
        level: str = "beginner",
        mode: str = "explain",
        hinglish: bool = False,
        follow_up: str = "",
        previous_context: str = "",
    ) -> dict:
        """Explain technical concepts, debug errors, generate revision notes, or answer follow-ups."""
        clean_topic = _clean_text(topic, 500)
        if not clean_topic:
            raise AIServiceError("Please enter a concept, question, or error to learn about.", status_code=400)

        level_desc = {
            "beginner": "beginner-friendly using everyday analogies and simple language",
            "intermediate": "intermediate with practical engineering trade-offs and code/architecture details",
            "advanced": "advanced covering internals, edge cases, complexity, and production considerations",
        }.get(level, "beginner-friendly")

        language_note = (
            "Write explanations in natural Hinglish (conversational Hindi-English mix written in Latin script, "
            "keeping technical terms in English, e.g., 'Stack ek LIFO data structure hota hai...')."
            if hinglish
            else "Write explanations in clear, simple English."
        )

        mode_instructions = {
            "explain": "Teach the concept clearly with intuition, step-by-step explanation, concrete examples, and practical use cases.",
            "summary": "Produce a concise, high-yield revision cheat-sheet with crisp bullet takeaways and key definitions.",
            "debug": "Diagnose the programming error or debugging concept: explain root cause, how to spot it, and how to fix/prevent it.",
            "followup": "Answer the learner's follow-up question directly while building on the previous explanation.",
        }.get(mode, "Teach the concept clearly.")

        system = (
            f"You are PrepAI Tutor, a patient, structured technical mentor. "
            f"Tailor the depth to be {level_desc}. {language_note} "
            f"{mode_instructions} Always return valid JSON matching the schema."
        )

        prompt_parts = [f"Topic / Query: {clean_topic}"]
        if previous_context:
            prompt_parts.append(f"Previous explanation context:\n{_clean_text(previous_context, 2000)}")
        if follow_up:
            prompt_parts.append(f"Learner follow-up question: {_clean_text(follow_up, 800)}")

        schema = {
            "type": "object",
            "properties": {
                "title": {"type": "string"},
                "summary": {"type": "string"},
                "explanation": {"type": "string"},
                "examples": {"type": "array", "items": {"type": "string"}},
                "use_cases": {"type": "array", "items": {"type": "string"}},
                "revision_notes": {"type": "array", "items": {"type": "string"}},
                "debugging_tips": {"type": "array", "items": {"type": "string"}},
                "follow_up_suggestions": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "title",
                "summary",
                "explanation",
                "examples",
                "use_cases",
                "revision_notes",
                "follow_up_suggestions",
            ],
        }
        raw = self._call([{"role": "user", "parts": [{"text": "\n\n".join(prompt_parts)}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed, dict) or not parsed.get("explanation"):
            raise AIServiceError("AI Tutor could not generate a valid explanation. Please try again.")

        return {
            "title": str(parsed.get("title") or clean_topic).strip(),
            "summary": str(parsed.get("summary", "")).strip(),
            "explanation": str(parsed.get("explanation", "")).strip(),
            "examples": [str(x).strip() for x in parsed.get("examples", []) if str(x).strip()],
            "use_cases": [str(x).strip() for x in parsed.get("use_cases", []) if str(x).strip()],
            "revision_notes": [str(x).strip() for x in parsed.get("revision_notes", []) if str(x).strip()],
            "debugging_tips": [str(x).strip() for x in parsed.get("debugging_tips", []) if str(x).strip()],
            "follow_up_suggestions": [
                str(x).strip() for x in parsed.get("follow_up_suggestions", []) if str(x).strip()
            ],
        }

    # ── D. Standalone AI Answer Evaluator ────────────────────────────────

    def evaluate_standalone_answer(
        self,
        topic: str,
        question: str,
        answer: str,
        difficulty: str = "medium",
    ) -> dict:
        """Evaluate a candidate's answer with correctness assessment, missing concepts, and study topics."""
        clean_question = _clean_text(question, 1000)
        clean_answer = _clean_text(answer, 5000)
        clean_topic = _clean_text(topic, 200) or "General Technical"
        if not clean_question or not clean_answer:
            raise AIServiceError("Both question and answer are required for evaluation.", status_code=400)

        system = (
            "You are an educational technical coach evaluating a learner's written answer. "
            "Assess technical correctness, identify missing concepts, suggest concrete technical improvements, "
            "provide a clean sample answer, and recommend related topics to study next. "
            "Keep feedback constructive; note that AI feedback is educational guidance, not an official recruiter evaluation."
        )
        prompt = (
            f"Topic: {clean_topic}\nDifficulty: {difficulty}\n\n"
            f"Question: {clean_question}\n\n"
            f'Learner Answer:\n"""{clean_answer}"""'
        )
        schema = {
            "type": "object",
            "properties": {
                "score": {"type": "number"},
                "correctness_assessment": {"type": "string"},
                "missing_concepts": {"type": "array", "items": {"type": "string"}},
                "technical_improvements": {"type": "array", "items": {"type": "string"}},
                "sample_answer": {"type": "string"},
                "suggested_topics": {"type": "array", "items": {"type": "string"}},
            },
            "required": [
                "score",
                "correctness_assessment",
                "missing_concepts",
                "technical_improvements",
                "sample_answer",
                "suggested_topics",
            ],
        }
        raw = self._call([{"role": "user", "parts": [{"text": prompt}]}], system, schema)
        parsed = self._parse(raw)
        if not parsed or not isinstance(parsed, dict) or not parsed.get("correctness_assessment"):
            raise AIServiceError("AI Answer Evaluator did not return valid feedback. Please try again.")

        return {
            "score": clamp_score(parsed.get("score")),
            "correctness_assessment": str(parsed.get("correctness_assessment", "")).strip(),
            "missing_concepts": [str(x).strip() for x in parsed.get("missing_concepts", []) if str(x).strip()],
            "technical_improvements": [
                str(x).strip() for x in parsed.get("technical_improvements", []) if str(x).strip()
            ],
            "sample_answer": str(parsed.get("sample_answer", "")).strip(),
            "suggested_topics": [str(x).strip() for x in parsed.get("suggested_topics", []) if str(x).strip()],
        }

