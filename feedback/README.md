# Feedback service

The app's **Feedback** button (top bar, and **Suggest to ViraLift** in the
Alias manager) sends a report to a small Google Apps Script web app,
[`Code.gs`](Code.gs), that runs under your Google account. Each report:

- arrives as an email to that account, with its images attached and
  **Reply** going to the sender's address (if they gave one);
- is logged as a row in the Google Sheet *ViraLift feedback*;
- has its images saved in the Drive folder *ViraLift feedback*.

No server, no extra account, no cost. The app sends only what the user sees
in the dialog: their message, an optional reply address, the images they
kept, the app version and OS, the page they were on and, if they tick it, the
end of the app log. Never sequences or GenBank files.

## Set up (once, about 5 minutes)

1. Go to <https://script.google.com> → **New project**. Name it *ViraLift feedback*.
2. Replace the contents of `Code.gs` with [`feedback/Code.gs`](Code.gs). Save.
3. Choose the **setup** function in the toolbar and click **Run**. Google asks
   for permission to send email as you and to create the sheet and folder:
   allow it. (For an unverified script it says *Google hasn't verified this
   app*: **Advanced → Go to ViraLift feedback**.)
4. **Deploy → New deployment** → type **Web app**:
   - *Execute as*: **Me**
   - *Who has access*: **Anyone**
   
   Click **Deploy** and copy the **Web app URL** (it ends in `/exec`).
5. Open that URL in a browser: it should show `{"ok":true,"service":"ViraLift feedback"}`.
6. Put the URL in `FEEDBACK_URL` in [`web/feedback.py`](../web/feedback.py),
   commit, and release. The Feedback button appears in builds that have it.

To try it before a release, run the app with
`VIRALIFT_FEEDBACK_URL=<url> python -m web --open`.

## Notes

- **Changing the script later:** edit it, then **Deploy → Manage deployments →
  Edit (pencil) → Version: New version → Deploy**. The URL stays the same, so
  installed apps keep working.
- **Where reports go:** set `NOTIFY_EMAIL` in `Code.gs` to send them to another
  address (for example a lab mailbox).
- **Limits:** the script takes up to 100 reports a day (`MAX_PER_DAY`), 4
  images of up to 4 MB each. Google's own daily email quota for the account
  also applies.
- **The key:** `APP_KEY` in `Code.gs` must match `FEEDBACK_KEY` in
  `web/feedback.py`. It ships inside the app, so it is not a secret: it only
  keeps stray requests out. Anyone could still send a report to the URL, which
  is why reports are rate-limited and only ever emailed to you.
