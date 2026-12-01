# PROJECT_PLAN.md — AI Career & Job Application Management Platform

> **Status note (2026-12-01):** this document describes the original full 14-phase
> roadmap from Phase 0 planning. Partway through, the scope was deliberately
> narrowed to a focused 20–25 hour MVP — see `TASKS.md`'s "MVP Scope" section for
> what was actually kept, merged, or postponed, and `README.md` for what's actually
> built and working today. This document remains useful as the original vision and
> rationale, but is no longer the current source of truth for scope.

## 1. What this is
A platform where a user can:
- manage their profile and CV(s)
- track job postings they're interested in / applying to
- move applications through a pipeline (saved → applied → interview → offer → rejected)
- get AI help: CV analysis & improvement suggestions, CV-to-job match scoring,
  interview question prep, and (later) Q&A over their own uploaded documents (RAG)
- see analytics on their job search (application volume, response rate, etc.)
- (admin) monitor AI usage/cost and moderate the system

## 2. Explicit non-goals (trimmed to keep this buildable)
- No job-board scraping/crawling in MVP. Jobs are added manually or pasted in by the
  user. (A scraper is a separate, much bigger project — can be a stretch phase later.)
- No multi-tenant "company/recruiter" side. This is a job-seeker tool only.
- No real-time chat/websockets. HTMX polling/partial-reloads are enough for our use cases.
- No SPA frontend (React/Vue). Django templates + HTMX cover everything we need here.
- No microservices. One Django project, cleanly separated into apps, deployed as one
  service (+ Celery worker once we need async).

## 3. Why each major technology is there
| Tech | Why | When introduced |
|---|---|---|
| Django | batteries-included, auth/ORM/admin out of the box, best for learning clean architecture | Phase 0 |
| PostgreSQL | relational data (users, jobs, applications) + later vector search | Phase 0 |
| Django Templates + Tailwind + HTMX | server-rendered, simple, no build-heavy JS SPA, HTMX gives SPA-like UX cheaply | Phase 0–1 |
| DRF | only for endpoints that are genuinely "API-shaped" (AI actions, HTMX JSON partials if needed) | Phase 5+ |
| Claude API | CV analysis, job matching, interview prep, RAG answers | Phase 5 |
| Celery + Redis | AI calls can take seconds; don't block HTTP requests; needed for retries/background work | Phase 5 or 6, whichever hits this problem first |
| pgvector | similarity search over embeddings for the RAG feature | Phase 8 |
| AWS (S3 at least) | durable file storage for CVs/documents in production; EC2/EB/ECS or simplest viable compute for deploy | Phase 14 |
| Docker | dev/prod parity, easy onboarding | Phase 12 |
| GitHub Actions | automated tests on push, lint checks | Phase 13 |

We will not add a technology "because it's industry standard" — only when a task in
`TASKS.md` genuinely requires it. If it turns out not needed, we skip it and I'll say so.

## 4. Roadmap (phases)
- **Phase 0 — Foundations & Planning** (this phase): scope, architecture, repo, tooling,
  bare Django skeleton. No features yet.
- **Phase 1 — Auth & User Profiles**: custom user model, registration/login/logout,
  profile (name, target role, location, bio, etc.)
- **Phase 2 — Job Management**: CRUD for job postings a user is tracking (title, company,
  description, link, source, salary, location, status=interested/not yet applied)
- **Phase 3 — Application Tracking**: pipeline/status model tied to a Job (saved → applied
  → phone screen → interview → offer → rejected/withdrawn), timeline/history, HTMX board
- **Phase 4 — CV Management**: upload CV (PDF/DOCX), versioning, set "active" CV,
  parse to plain text for later AI use
- **Phase 5 — AI CV Analysis**: Claude API integration, structured critique
  (strengths/gaps/ATS issues), AI call logging/monitoring built in from day 1
- **Phase 6 — AI Job Matching**: score a CV against a specific job description, highlight
  missing skills/keywords
- **Phase 7 — Interview Preparation**: AI-generated likely questions + model answers based
  on job + CV
- **Phase 8 — Document-based RAG**: upload supporting docs (job research notes, past
  answers, portfolio notes), embed with pgvector, ask questions grounded in them
- **Phase 9 — Analytics**: dashboards (applications over time, funnel conversion,
  response rate, AI usage stats)
- **Phase 10 — Admin tools**: Django admin customization, AI cost/usage monitoring views,
  basic moderation
- **Phase 11 — Testing hardening**: fill gaps, coverage target, factory fixtures
- **Phase 12 — Dockerization**: Dockerfile + docker-compose (web, db, redis, worker)
- **Phase 13 — CI/CD**: GitHub Actions (lint, test, build) on PRs
- **Phase 14 — Deployment**: production settings, S3 storage, chosen host, env/secrets management

Each phase is broken into tasks only when we reach it (see `TASKS.md` for the *current*
phase's tasks — we don't pre-plan every phase in detail up front, that would go stale).

## 5. Definition of done (per phase)
- Feature works end-to-end through the UI (not just admin/shell)
- Has tests (model/view/service as applicable)
- Docs updated (`PROGRESS.md`, `TASKS.md` checked off, `LEARNING_LOG.md` if new concepts)
- Committed with a clear message
