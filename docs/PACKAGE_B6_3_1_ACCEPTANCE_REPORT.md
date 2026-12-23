# FACTORY OS — B6.3.1 Windows Acceptance Report

- **Environment:** Windows 11, PostgreSQL 18.3 isolated lab cluster (`127.0.0.1:55432`, `factory_os_test`, restricted role `factory_os_tester` with `NOCREATEDB`).
- **UI:** Arabic RTL and English LTR placement interface preserved at `apps/web/src/app/placement/page.tsx`.
- **Production Blocker:** Package A independent Windows-profile recovery (`docs/PACKAGE_A_RECOVERY_VALIDATION.md`) remains open.
