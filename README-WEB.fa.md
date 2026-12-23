# نسخه وب ALi-Aigent

داشبورد فارسی برای یادداشت‌ها، تولید پیش‌نویس با Anthropic و صف تأیید؛ ساخته‌شده برای Cloudflare Pages و D1.

## امکانات و ایمنی
- داشبورد آمار، یادداشت‌ها و پیش‌نویس‌ها
- تولید محتوای فارسی برای اینستاگرام و یوتیوب با Anthropic API
- تأیید/رد دستی؛ تأیید به معنی انتشار خودکار نیست
- ورود با رمز مدیریت و کوکی HttpOnly و امضای HMAC
- کلید Anthropic فقط در سمت سرور

## راه‌اندازی
1. یک D1 با نام `ali-aigent-db` بساز و شناسه آن را جایگزین `REPLACE_WITH_D1_DATABASE_ID` در `wrangler.toml` کن.
2. از ریشه مخزن اجرا کن: `npx wrangler d1 migrations apply ali-aigent-db --remote`
3. Secretها را تنظیم کن:
   - `npx wrangler pages secret put ADMIN_PASSWORD --project-name ali-aigent`
   - `npx wrangler pages secret put SESSION_SECRET --project-name ali-aigent`
   - `npx wrangler pages secret put ANTHROPIC_API_KEY --project-name ali-aigent`
4. در Cloudflare Dashboard → Workers & Pages → ali-aigent → Settings → Functions → D1 database bindings، متغیر `DB` را به `ali-aigent-db` وصل کن.
5. انتشار: `npx wrangler pages project create ali-aigent` و سپس `npx wrangler pages deploy public --project-name ali-aigent`.

برای مدل دلخواه، متغیر محیطی `ANTHROPIC_MODEL` قابل تنظیم است. مدل پیش‌فرض فعلی در Worker قرار دارد.

## اجرای محلی
`npx wrangler pages dev public` و در فایل محلی `.dev.vars` (هرگز commit نکن):
```
ADMIN_PASSWORD=رمز-قوی
SESSION_SECRET=یک-راز-تصادفی-طولانی
ANTHROPIC_API_KEY=کلید-خودت
```

## نکات مهم
- فراخوانی Anthropic API ممکن است هزینه داشته باشد؛ بررسی تعرفه و مصرف بر عهده صاحب کلید است.
- این نسخه محتوا را تولید و برای بررسی ذخیره می‌کند؛ اتصال انتشار خودکار Instagram/YouTube هنوز فعال نیست و نیازمند OAuth رسمی و مجوزهای جداگانه است.
- برای Cloudflare Pages از دستور `wrangler pages deploy` استفاده کن، نه `wrangler deploy`.
