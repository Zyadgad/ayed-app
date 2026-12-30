# عائد — تطبيق أصحاب المحلات (iOS)

تطبيق Capacitor يفتح لوحة عائد (ayedcard.com) مع مميزات الجوال: مسح الكود بالكاميرا، اهتزاز عند الختم، إشعارات للمالك.

البناء يتم تلقائياً على GitHub Actions (macOS) ويترفع مباشرة لـ App Store Connect.

أسرار المستودع المطلوبة (Settings → Secrets → Actions):
- `ASC_KEY_ID` — رقم مفتاح App Store Connect API
- `ASC_ISSUER_ID` — Issuer ID
- `ASC_KEY_P8` — محتوى ملف المفتاح AuthKey_XXXX.p8
