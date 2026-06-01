"""TraceMind application entrypoint.

Usage:
    uvicorn main:app --reload
    python main.py --serve-api
"""

import os
import sys

from dotenv import load_dotenv

# Add current directory to path for proper imports
sys.path.insert(0, os.path.dirname(__file__))
load_dotenv()

# Import with proper path setup
from mvc.app_factory import app
from mvc.cli import main_cli, run_api
from mvc.services.ingestion_pipeline import run_pipeline


if __name__ == "__main__":
    main_cli()
