import json

from django.db import IntegrityError, transaction

from apps.ai_core.client import ClaudeAPIError
from apps.ai_core.models import AIInteraction
from apps.ai_core.services import call_claude_and_log

from .models import CVAnalysis

REQUIRED_FIELDS = {
    "match_score": int,
    "strengths": list,
    "missing_skills": list,
    "relevant_experience": list,
    "suggestions": list,
}


class AnalysisError(Exception):
    """Anything that prevents us from producing a usable CVAnalysis."""


def _build_prompt(cv_text: str, job_description: str) -> str:
    return f"""You are a career coach helping a job seeker understand how well their
CV matches a specific job description.

CV TEXT:
{cv_text}

JOB DESCRIPTION:
{job_description}

Respond with ONLY a single valid JSON object (no markdown fences, no extra
commentary) with exactly these keys:
- "match_score": an integer from 0 to 100 representing overall fit
- "strengths": a list of short strings describing what matches well
- "missing_skills": a list of short strings naming skills/keywords the CV is
  missing for this job
- "relevant_experience": a list of short strings highlighting CV experience
  relevant to this job
- "suggestions": a list of short strings with concrete improvement suggestions

Example shape:
{{"match_score": 72, "strengths": ["..."], "missing_skills": ["..."], "relevant_experience": ["..."], "suggestions": ["..."]}}
"""


def _parse_and_validate(raw_text: str) -> dict:
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as exc:
        raise AnalysisError("Claude's response was not valid JSON.") from exc

    if not isinstance(data, dict):
        raise AnalysisError("Claude's response was not a JSON object.")

    for field, expected_type in REQUIRED_FIELDS.items():
        if field not in data:
            raise AnalysisError(f"Claude's response is missing required field '{field}'.")
        if not isinstance(data[field], expected_type):
            raise AnalysisError(f"Claude's response field '{field}' had an unexpected type.")

    score = data["match_score"]
    # bool is a subclass of int in Python, so isinstance(True, int) is True -
    # explicitly reject it so {"match_score": true, ...} doesn't slip through.
    if isinstance(score, bool) or not (0 <= score <= 100):
        raise AnalysisError("Claude's response had an invalid or out-of-range match_score.")

    return data


def get_or_create_analysis(user, cv, application) -> CVAnalysis:
    """
    Return an existing CVAnalysis for this (cv, application) pair if one
    already exists - no new API call, no new charge, instant result. Only
    calls Claude when there is genuinely no saved analysis yet.

    `cv` and `application` must already be ownership-verified by the caller
    (fetched with user=request.user) - this function trusts the objects it's
    given, not raw IDs.
    """
    existing = (
        CVAnalysis.objects.filter(cv=cv, application=application, user=user)
        .order_by("-created_at")
        .first()
    )
    if existing:
        return existing

    if not cv.extracted_text.strip():
        raise AnalysisError(
            "This CV has no extracted text to analyze. Try re-uploading it."
        )
    if not application.job_description.strip():
        raise AnalysisError(
            "This application has no job description to compare against."
        )

    prompt = _build_prompt(cv.extracted_text, application.job_description)

    try:
        response, interaction = call_claude_and_log(
            user, AIInteraction.Feature.CV_ANALYSIS, prompt
        )
    except ClaudeAPIError as exc:
        raise AnalysisError(f"AI analysis failed: {exc}") from exc

    data = _parse_and_validate(response.content)

    try:
        with transaction.atomic():
            return CVAnalysis.objects.create(
                user=user,
                cv=cv,
                application=application,
                ai_interaction=interaction,
                match_score=data["match_score"],
                strengths=data["strengths"],
                missing_skills=data["missing_skills"],
                relevant_experience=data["relevant_experience"],
                suggestions=data["suggestions"],
            )
    except IntegrityError:
        # Another request for this exact (user, cv, application) won the race
        # and saved its analysis first (enforced by the UniqueConstraint on
        # CVAnalysis.Meta). Rather than erroring, just return that one - the
        # Claude call we just made was wasted, but no duplicate row is saved
        # and the user still gets a usable result.
        return CVAnalysis.objects.get(cv=cv, application=application, user=user)
