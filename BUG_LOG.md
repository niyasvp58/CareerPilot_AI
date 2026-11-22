# BUG_LOG.md

Real bugs we hit during development, root cause, and the fix — so we don't repeat them.

## 2026-11-22 pytest-django couldn't create the test database
- Symptom: `pytest` failed with a Postgres permission error while trying to
  `CREATE DATABASE "test_career_platform"`.
- Root cause: our app's Postgres role (`career_platform_user`) was created without the
  `CREATEDB` privilege, but Django's test runner needs to create/drop a throwaway test
  database for every test run.
- Fix: `ALTER USER career_platform_user CREATEDB;`
- Prevention / takeaway: the app's DB user needs more than just access to its own
  database in dev — it also needs `CREATEDB` so the test suite can spin up
  `test_<dbname>`. Not needed for the production role, which never runs tests.

<!-- Example entry format:
## [date] Short title
- Symptom:
- Root cause:
- Fix:
- Prevention / takeaway:
-->
