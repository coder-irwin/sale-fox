"""Open the persistent mailbox profile for a rediffmail ID in a visible Chrome window, so a person can log in
ONCE (they type the password themselves). The session stays in ~/.sale-fox/chrome-profiles/mailbox/<id>
and the backend's OTP reader re-uses it (DevTools port 9700+n). Usage: open_mailbox.py salefox.demo3@rediffmail.com"""
import subprocess, sys, zlib
from pathlib import Path
mail_id = sys.argv[1].strip().lower()
profile = Path.home() / ".sale-fox" / "chrome-profiles" / "mailbox" / mail_id.replace("@", "_at_")
profile.mkdir(parents=True, exist_ok=True)
port = 9700 + zlib.crc32(mail_id.encode()) % 90
subprocess.Popen(["/Applications/Google Chrome.app/Contents/MacOS/Google Chrome", f"--user-data-dir={profile}",
                  f"--remote-debugging-port={port}", "--no-first-run", "--no-default-browser-check",
                  "https://mail.rediff.com/cgi-bin/login.cgi"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                 start_new_session=True)
print(f"opened mailbox window for {mail_id} (profile {profile.name}, port {port})")
