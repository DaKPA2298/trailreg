import datetime as dt

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

app = FastAPI(title="TrailPlan")


# ---------- Data shapes ----------

class BlockSettings(BaseModel):
    """How many weeks each training block lasts."""
    base_weeks: int = Field(8, ge=0, le=52)
    specific_weeks: int = Field(8, ge=0, le=52)
    taper_weeks: int = Field(2, ge=0, le=8)


class RaceIn(BaseModel):
    """What you enter when adding a race."""
    name: str
    race_date: dt.date
    distance_km: float | None = None
    elevation_m: int | None = None


# ---------- Storage (just in memory for now; a database comes in week 3) ----------

settings = BlockSettings()
races: list[dict] = []
next_id = 1


# ---------- The planning logic ----------

def monday_of(day: dt.date) -> dt.date:
    return day - dt.timedelta(days=day.weekday())


def build_plan(race_date: dt.date, s: BlockSettings, today: dt.date | None = None) -> dict:
    today = today or dt.date.today()
    if race_date <= today:
        raise ValueError("The race date must be in the future.")

    first_monday = monday_of(today)
    race_monday = monday_of(race_date)
    total_weeks = (race_monday - first_monday).days // 7 + 1  # includes race week

    # Fill the blocks backwards from the race.
    wanted = (["Base"] * s.base_weeks
              + ["Specific"] * s.specific_weeks
              + ["Taper"] * s.taper_weeks)

    warning = None
    if len(wanted) > total_weeks:
        phases = wanted[-total_weeks:]  # cuts base first, then specific
        warning = (f"Only {total_weeks} weeks available, but your blocks need "
                   f"{len(wanted)}. The earlier blocks were shortened.")
    else:
        phases = ["General"] * (total_weeks - len(wanted)) + wanted

    weeks = []
    for i, phase in enumerate(phases):
        start = first_monday + dt.timedelta(weeks=i)
        weeks.append({
            "week": i + 1,
            "starts": start,
            "ends": start + dt.timedelta(days=6),
            "phase": phase,
            "weeks_to_race": total_weeks - i - 1,
        })

    return {
        "days_until_race": (race_date - today).days,
        "weeks_in_plan": total_weeks,
        "warning": warning,
        "weeks": weeks,
    }


# ---------- Web addresses (endpoints) ----------

@app.get("/settings")
def get_settings():
    return settings


@app.put("/settings")
def update_settings(new_settings: BlockSettings):
    global settings
    settings = new_settings
    return settings


@app.post("/races")
def add_race(race: RaceIn):
    global next_id
    if race.race_date <= dt.date.today():
        raise HTTPException(status_code=400, detail="The race date must be in the future.")
    new_race = {"id": next_id, **race.model_dump()}
    races.append(new_race)
    next_id += 1
    return new_race


@app.get("/races")
def list_races():
    return sorted(races, key=lambda r: r["race_date"])


@app.get("/races/{race_id}/plan")
def get_plan(race_id: int):
    for race in races:
        if race["id"] == race_id:
            return {"race": race, **build_plan(race["race_date"], settings)}
    raise HTTPException(status_code=404, detail="Race not found")


@app.delete("/races/{race_id}")
def delete_race(race_id: int):
    for race in races:
        if race["id"] == race_id:
            races.remove(race)
            return {"deleted": race_id}
    raise HTTPException(status_code=404, detail="Race not found")