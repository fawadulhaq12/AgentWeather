"""AgentWeather configuration. API credentials are read from environment variables."""
import os
from dotenv import load_dotenv

load_dotenv()

CITY = os.getenv("CITY", "Islamabad")
LATITUDE = float(os.getenv("LATITUDE", "33.6844"))
LONGITUDE = float(os.getenv("LONGITUDE", "73.0479"))
TIMEZONE = os.getenv("TIMEZONE", "Asia/Karachi")
FORECAST_HOURS = 24
