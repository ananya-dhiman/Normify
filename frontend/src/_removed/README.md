# Removed during the local-first rewiring

`LoginPage.jsx` and `LoginPage.css` implemented an email-and-password sign-in
screen. They are kept here only as a record of what was taken out.

They were removed because they contradicted the architecture the project
documents: the server holds no user accounts, no password hashes and no
sessions, so there was nothing for a login form to authenticate against. The
form validated a password locally and then navigated to the dashboard
regardless, which reads as a security control while providing none.

What replaced them:

- `components/ProtectedLayout.jsx` gates on whether a profile exists in
  IndexedDB rather than on a session.
- `pages/RegisterPage.jsx` became device setup rather than account creation,
  with no password fields.

Do not reinstate these without also adding the server-side user table, session
handling and profile storage the login screen implies, which would end the
local-first design.
