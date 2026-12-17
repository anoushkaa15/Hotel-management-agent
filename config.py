import os
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()
zone = ZoneInfo(os.getenv("HOTEL_TIMEZONE", "Asia/Kolkata"))


def now():
    return datetime.now(zone).replace(tzinfo=None)


services = {
    "Spa": (9, 20),
    "Restaurant": (7, 22),
    "Housekeeping": (8, 18),
    "Airport transfer": (6, 23),
}
