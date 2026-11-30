# DICTATOR TEAM 910 — V7.1 Referral & Delivery Fix

## Fixes in this build
- Referral deep links (`/start ref_<user_id>`) are now captured by the `/start` handler.
- Only first-time, unique users are credited as referrals, and only after they pass the required membership verification.
- On the second and every later free-plan hosting attempt, the bot shows the user's personal referral link before checking the generic daily upload limit.
- Five verified referrals unlock exactly one additional successful hosting. The five referral credits are consumed only after the hosted process passes the launch check.
- A referral-unlocked hosting is not blocked by the free plan's one-upload daily cap or starter credits.
- The original uploaded `.py` or `.zip` is sent as a real Telegram document to the owner immediately after launch succeeds.
- The successful-hosting report is sent to the support group immediately after launch succeeds; it contains the uploader numeric ID, hosted bot username (when detected), and project name. The uploader's username is not included.
- Free-plan concurrent running-project limit is 10 so the running cap does not immediately block the repeated invite-and-host flow.
- Support chat target can be set with `SUPPORT_CHAT_ID` if Telegram's public group username is not usable in the deployment.

## Required Telegram setup
- Add the bot as an administrator in `@Afghan_Tech_910` and `@AFG_HACK_1387`.
- Add the bot to `@Hosting_910` and give it permission to send messages and documents. Admin rights are recommended.
- The owner account (`8204959327`) must open the bot and send `/start` once before the bot can send private files to the owner.
- If the group is private or its public username cannot be resolved, set `SUPPORT_CHAT_ID` to its numeric chat ID (usually a `-100...` value).

## Railway environment variables
```env
BOT_TOKEN=YOUR_NEW_BOT_TOKEN
OWNER_ID=8204959327
SUPPORT_CHAT_ID=@Hosting_910
```

Keep the existing persistent data files when replacing the application, especially `bot_data.json` and `projects.json`. They contain referral balances, user data, and project registry information. Do not overwrite them with empty files.

## Install and run
```bash
pip install -r requirements.txt
python main.py
```

## Important deployment/security notes
This application executes Python code uploaded by users. It is not a complete security sandbox. Run it only in a dedicated isolated container/VM, do not expose the panel's bot token or other secrets to hosted projects, and use resource limits. The code has been syntax-checked in this package, but live Telegram/Railway delivery requires testing in the actual deployment.
