# Production checklist

Work needed before OneTrainer is used by real people on a public address. Tackle the items in order.

## Stability and security

- [x] **1. Error handling.** Oversized IDs in a URL now return "Page not found", and errors use the app's page layout.
- [x] **2. Password rules.** New accounts need at least 8 characters, and common or email-based passwords are rejected. Existing accounts are unchanged.
- [x] **3. Login rate limiting.** 5 failures for one account, or 30 across accounts, from one address block sign-in for up to 15 minutes. Behind a proxy this needs `REPBOOK_TRUSTED_PROXIES` (see item 9).
- [ ] **4. Sessions.** A copied session cookie still works after logout. No session lifetime is set.
- [ ] **5. Password change and reset.** Neither exists. Reset needs an email provider or a manual admin command.
- [ ] **6. Security headers.** No Content-Security-Policy, frame protection, `nosniff` or HSTS.
- [ ] **7. Input limits.** Client names, goals, plan names and set counts have no sensible upper limit.
- [ ] **8. Remove the old recording page.** `/clients/<id>/record` is not linked from the app and accepts huge set counts, which CSV export expands row by row.

## Operations

- [ ] **9. Production configuration.** Pin dependency versions, add the production server to `requirements.txt`, and set `REPBOOK_TRUSTED_PROXIES` for the chosen host, then confirm that the app sees real visitor addresses.
- [ ] **10. Database.** Add automated backups, a tested restore, and versioned migrations. Decide whether to enable write-ahead logging.
- [ ] **11. Logging and health check.** No application logging setup or health endpoint.
- [ ] **12. Tests and CI.** Tests are in files for charts, exports and sync only. Add login, permission, planning and invitation tests, and run them automatically on each pull request.

## Product decisions

- [ ] **13. Time zone and units.** Dates use New York time for everyone, and weights are in pounds only.
- [ ] **14. Account deletion and privacy notice.** The app stores body weight and training data, with no way to delete an account.

## Launch

- [ ] **15. Deploy over HTTPS** and verify that data survives a restart (task 10.1). See [DEPLOYMENT.md](DEPLOYMENT.md).
- [ ] **16. Test on phones.** iPhone Safari and Android Chrome, including offline recording, readability and reopening the app (tasks 10.2 and 10.3).
- [ ] **17. Demo data and rehearsal** (task 10.4).

## Optional

- [ ] **F9. History search and filters** by exercise and date range.
