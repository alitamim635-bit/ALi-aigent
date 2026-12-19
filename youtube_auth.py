"""یک‌بار اجرا کن تا refresh token یوتیوب را بگیری (فقط دسترسی آپلود).
پیش‌نیاز: pip install google-auth-oauthlib  و فایل client_secret.json (OAuth نوع Desktop)."""
from google_auth_oauthlib.flow import InstalledAppFlow

flow = InstalledAppFlow.from_client_secrets_file(
    "client_secret.json", ["https://www.googleapis.com/auth/youtube.upload"]
)
creds = flow.run_local_server(port=0, prompt="consent")
print("\nاین سه مقدار را در .env بگذار (و جایی چاپ یا commit نکن):")
print(f"YT_CLIENT_ID={creds.client_id}")
print(f"YT_CLIENT_SECRET={creds.client_secret}")
print(f"YT_REFRESH_TOKEN={creds.refresh_token}")
