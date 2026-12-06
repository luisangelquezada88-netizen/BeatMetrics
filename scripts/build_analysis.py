"""Wrapper CLI para construir la capa analítica.

Uso:
    python scripts/build_analysis.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.mongo import close_mongo_client
from src.prepare_analysis_dataset import main


if __name__ == "__main__":
    try:
        main()
    finally:
        close_mongo_client()
