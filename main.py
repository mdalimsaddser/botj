import requests
import time
import re
import logging
import urllib3
from datetime import datetime

import pycountry
from phonenumbers import parse, region_code_for_number

# ================== CONFIG ==================
BOTS = [
    {
        "BOT_TOKEN": "8360458696:AAE2jhLfMaqf4p7bEEAsbMsSf9WhPeFasu0",
        "CHAT_IDS": ["-1003593058615"]
    }
]

PHPSESSID = "df2817r8oa5tfnbdelv1kco05d"
DEFAULT_COUNTRY_CODE = "91"
FLAG_FILE = "flag.txt"
FETCH_INTERVAL = 2  # seconds

# ================== LOGGING ==================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-8s | %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)

urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# ================== GLOBALS ==================
country_flags: dict[str, str] = {}
last_sent_code: str | None = None


class OTPBot:
    """OTP Fetch + Telegram Notify Bot"""

    def __init__(self, bots: list[dict], php_session: str):
        self.bots = bots
        self.cookies = {"PHPSESSID": php_session}
        self.headers = {
            "Accept": "application/json, text/javascript, */*; q=0.01",
            "Accept-Language": "en-US,en;q=0.9",
            "Connection": "keep-alive",
            "Referer": "http://185.2.83.39/ints/agent/SMSCDRReports",
            "User-Agent": (
                "Mozilla/5.0 (Linux; Android 10) "
                "AppleWebKit/537.36 (KHTML, like Gecko) "
                "Chrome/137.0.0.0 Mobile Safari/537.36"
            ),
            "X-Requested-With": "XMLHttpRequest",
        }

    # ================== FLAGS ==================
    def load_country_flags(self, file_path: str = FLAG_FILE) -> None:
        """Load country flags from file"""
        global country_flags

        try:
            with open(file_path, "r", encoding="utf-8") as file:
                for line in file:
                    code, flag = line.strip().split(" ")
                    country_flags[code.upper()] = flag

            logging.info("🌍 Loaded %d country flags", len(country_flags))

        except Exception as exc:
            logging.warning("⚠️ Failed to load flags: %s", exc)

    # ================== HELPERS ==================
    def get_country_info(self, phone_number: str) -> str:
        """Detect country flag and name from phone number"""
        try:
            digits = re.sub(r"\D", "", phone_number)
            if len(digits) <= 10:
                digits = DEFAULT_COUNTRY_CODE + digits

            number = parse(f"+{digits}", None)
            region = region_code_for_number(number)

            if not region:
                return "🌐 Unknown"

            flag = country_flags.get(region.upper(), "")
            country = pycountry.countries.get(alpha_2=region.upper())
            country_name = country.name if country else "Unknown"

            return f"{flag} {country_name}"

        except Exception:
            return "🌐 Unknown"

    @staticmethod
    def mask_number(number: str) -> str:
        """Mask phone number"""
        digits = re.sub(r"\D", "", number)
        if len(digits) >= 10:
            return f"{digits[:4]}###${digits[-4:]}"
        return number

    @staticmethod
    def today_range() -> tuple[str, str]:
        today = datetime.now().strftime("%Y-%m-%d")
        return f"{today} 00:00:00", f"{today} 23:59:59"

    # ================== OTP FETCH ==================
    def fetch_latest_otp(self) -> dict:
        start, end = self.today_range()
        url = "http://185.2.83.39/ints/agent/res/data_smscdr.php"

        params = {
            "fdate1": start,
            "fdate2": end,
            "fg": "0",
            "sEcho": "1",
            "iColumns": "9",
            "sColumns": ",,,,,,,,",
            "iDisplayStart": "0",
            "iDisplayLength": "1",
            "iSortCol_0": "0",
            "sSortDir_0": "desc",
            "iSortingCols": "1",
        }

        try:
            response = requests.get(
                url,
                params=params,
                cookies=self.cookies,
                headers=self.headers,
                verify=False,
                timeout=10,
            )
            response.raise_for_status()
            return response.json()

        except Exception as exc:
            logging.error("❌ OTP fetch failed: %s", exc)
            return {}

    # ================== TELEGRAM ==================
    def send_telegram_message(self, number: str, message_text: str, service: str) -> None:
        now = datetime.now().strftime("%d-%m-%Y %H:%M:%S")

        otp_match = re.search(r"(\d{3}-\d{3}|\d{5,6})", message_text)
        otp_code = otp_match.group(1) if otp_match else "N/A"

        country_info = self.get_country_info(number)
        masked_number = self.mask_number(number)

        message = (
            f"<b>{country_info} {service} OTP Received</b>\n"
            f"<code>━━━━━━━━━━━━━━━━━━</code>\n"
            f"🔐 <b>OTP:</b> <code>{otp_code}</code>\n"
            f"📱 <b>Number:</b> <code>{masked_number}</code>\n"
            f"🛡️ <b>Service:</b> <code>{service}</code>\n"
            f"🕒 <b>Time:</b> <code>{now}</code>\n"
            f"<code>━━━━━━━━━━━━━━━━━━</code>\n"
            f"📝 <b>Full Message:</b>\n<pre>{message_text}</pre>"
        )

        keyboard = {
            "inline_keyboard": [[
                {"text": "🚀 Number File", "url": "https://t.me/+CRBgr_GYISplNTBl"}
            ]]
        }

        for bot in self.bots:
            for chat_id in bot["CHAT_IDS"]:
                url = f"https://api.telegram.org/bot{bot['BOT_TOKEN']}/sendMessage"
                payload = {
                    "chat_id": chat_id,
                    "text": message,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                    "reply_markup": keyboard,
                }

                try:
                    res = requests.post(url, json=payload, timeout=10)
                    res.raise_for_status()
                    logging.info("✅ OTP sent to %s", chat_id)

                except Exception as exc:
                    logging.error("❌ Telegram send failed: %s", exc)

    # ================== MAIN LOOP ==================
    def run(self) -> None:
        global last_sent_code

        logging.info("🚀 OTP Bot Started")

        while True:
            try:
                data = self.fetch_latest_otp()

                if data.get("aaData"):
                    latest = data["aaData"][0]
                    number = latest[2] or "Unknown"
                    message = latest[5]
                    service = latest[3] or "Unknown"

                    if message != last_sent_code:
                        self.send_telegram_message(number, message, service)
                        last_sent_code = message
                    else:
                        logging.info("⏩ Duplicate OTP skipped")

            except Exception as exc:
                logging.error("Main loop error: %s", exc)

            time.sleep(FETCH_INTERVAL)


# ================== ENTRY POINT ==================
if __name__ == "__main__":
    bot = OTPBot(BOTS, PHPSESSID)
    bot.load_country_flags()
    bot.run()
