"""
Shared utility functions. Date math, ROI calcs, etc.
Most logic currently lives as computed properties on the models;
add here when something needs to be reused across routes.
"""

from datetime import date


def days_between(start: date | None, end: date | None) -> int | None:
    if not start or not end:
        return None
    return (end - start).days


def get_default_state() -> str:
    import json
    from pathlib import Path
    settings_file = Path(__file__).resolve().parent.parent / "instance" / "settings.json"
    if settings_file.exists():
        try:
            with open(settings_file, "r") as f:
                data = json.load(f)
                return data.get("default_state", "MI").upper()
        except Exception:
            pass
    return "MI"


def set_default_state(state: str) -> None:
    import json
    from pathlib import Path
    instance_dir = Path(__file__).resolve().parent.parent / "instance"
    instance_dir.mkdir(exist_ok=True)
    settings_file = instance_dir / "settings.json"
    
    data = {}
    if settings_file.exists():
        try:
            with open(settings_file, "r") as f:
                data = json.load(f)
        except Exception:
            pass
            
    data["default_state"] = state.upper()
    with open(settings_file, "w") as f:
        json.dump(data, f)

