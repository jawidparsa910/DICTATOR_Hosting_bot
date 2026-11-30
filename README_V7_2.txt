DICTATOR TEAM 910 - V7.2 PATCH

Changes:
1. When a non-premium user has hosted at least one project, the next upload is gated by 5 verified unique referrals. The gate is evaluated before the ordinary daily upload limit, and prior hosting is detected from referral counters, upload statistics, and registered projects.
2. The lock message shows the personal deep link and verified invite balance.
3. On successful launch, the exact original Telegram document is resent to OWNER_ID using its Telegram file_id. This sends the actual .py or .zip attachment, not a filesystem path or a text description. A server-side file copy remains as fallback.
4. Support group success report remains sent to SUPPORT_CHAT_ID after successful launch.

Important setup:
- Set BOT_TOKEN and OWNER_ID in Railway variables.
- Keep existing bot_data.json and projects.json; do not delete them.
- Owner account must open the bot and send /start before the bot can DM the owner.
- Bot must be in @Hosting_910 with permission to send messages. For membership verification, it must be admin/member with permission to inspect members in both required channels and the support group; admin status is recommended.
- Invite credits count only for new users who start with the personal ref link and complete all three required memberships.

Validation: main.py passed Python syntax compilation. Live Telegram/Railway delivery and referral flows still require a live test.
