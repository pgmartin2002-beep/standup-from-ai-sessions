# ADR-005: Calendar Providers for v1

- **Status:** Proposed
- **Date:** 2026-12-22
- **Owners:** @seirg, @pgmartin2002-beep

## Context
`docs/intent.md` leaves open how to support calendars. Outlook 365 and Google Calendar differ in sign-in, API and consent rules, so they are separate specs (011 and 012). Constraints: both stay optional, credentials belong to the user and live in the OS credential store, and first use of the app stays under 5 minutes without any calendar.

Facts checked in the official documentation on 2026-12-22, not yet tested in a real tenant:
- **Outlook 365:** reading the user's calendar needs the per-user permission [`Calendars.ReadBasic`](https://learn.microsoft.com/en-us/graph/api/user-list-calendarview), for work and personal accounts. Under [Microsoft's default consent policy](https://learn.microsoft.com/en-us/entra/identity/enterprise-apps/manage-app-consent-policies), users in an organization cannot approve it themselves; an administrator must.
- **Google Calendar:** while the OAuth app is in [testing status](https://support.google.com/cloud/answer/15549945?hl=en), it is limited to 100 test users and each authorization expires after 7 days. Requesting calendar scopes without verification shows an "unverified app" warning.

## Options Considered
1. **One provider in v1:** Pros: less work, one consent process. Cons: leaves out users of the other calendar.
2. **Both providers in v1, as independent specs:** Pros: covers both groups of users; each has its own sign-in and fails on its own. Cons: one more full spec, and two app registrations to maintain.

For Outlook access:
1. **Microsoft Graph REST API directly:** Pros: few dependencies; v1 needs only one or two read calls. Cons: paging and retries are ours to handle.
2. **Microsoft Graph SDK:** Pros: typed client that covers more of the API. Cons: larger dependency for little use in v1.

## Decision
- Ship **both calendars in v1**, as independent optional specs: 011 Outlook 365, then 012 Google Calendar. Outlook goes first because the Teams source planned for v2 reuses its Microsoft Graph connection.
- For Outlook, call the **Microsoft Graph REST API directly** and keep sign-in, token storage and consent status in a reusable module. Revisit the SDK if Teams needs much more of the API.
- A user can connect either calendar, both or none. The same meeting found in both appears once.

## Consequences
- The constitution allows two calendar providers in v1 (v1.1.0).
- Calendars remain last in the delivery order: the app must already be installable and useful without them.
- Before planning 011, test consent in a real tenant. If an administrator does not approve it, that organization's users cannot use the Outlook source, and the UI must explain why.
- Before planning 012, decide how the Google OAuth app is published, because testing status forces users to sign in again every 7 days.
