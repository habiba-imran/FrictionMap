"""Exact local SDK artifact path and availability; no user-controlled paths."""
from pathlib import Path

SDK_VERSION='1.0.0'
SDK_FILENAME='frictionmap-sdk-1.0.0.js'
SDK_ARTIFACT=Path(__file__).resolve().parents[1]/'frictionmap_sdk'/'dist'/SDK_FILENAME


def sdk_status():
    return 'available' if SDK_ARTIFACT.is_file() else 'pending'
