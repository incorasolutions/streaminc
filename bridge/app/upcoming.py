"""Home's "Just arrived" and "This week" rows, from Sonarr's and Radarr's own data (no internet needed).

Just arrived: episodes and movies imported in the last few days, one card per series, marked NEW.
This week: episodes airing and movies coming out (in cinemas, digital, on disc) in the next 7 days, one card
per series, soonest first. Pure functions over what the *arr apps return, so they're easy to test.
"""
from __future__ import annotations

import datetime as dt
from typing import Callable

ARRIVED_DAYS = 3
WEEK_DAYS = 7


def _date(s: str | None) -> dt.datetime | None:
    if not s:
        return None
    try:
        d = dt.datetime.fromisoformat(s.replace("Z", "+00:00"))
    except ValueError:
        return None
    return d if d.tzinfo else d.replace(tzinfo=dt.timezone.utc)


def day_name(d: dt.date, today: dt.date) -> str:
    """Today, Tomorrow, Yesterday, or e.g. "Thu 10 Dec"."""
    delta = (d - today).days
    if delta == 0:
        return "Today"
    if delta == 1:
        return "Tomorrow"
    if delta == -1:
        return "Yesterday"
    return f"{d:%a} {d.day} {d:%b}"


def episode_code(eps: list[tuple[int, int]]) -> str:
    """[(3, 5)] → S03E05; [(3, 4), (3, 5)] → S03E04–E05; more, or spread over seasons → "4 new episodes"."""
    eps = sorted(set(eps))
    if not eps:
        return ""
    s, e = eps[0]
    if len(eps) == 1:
        return f"S{s:02d}E{e:02d}"
    if len({x for x, _ in eps}) == 1 and eps[-1][1] - e == len(eps) - 1 and len(eps) <= 3:
        return f"S{s:02d}E{e:02d}–E{eps[-1][1]:02d}"
    return f"{len(eps)} episodes"


def just_arrived(imports: list[dict], series: dict[int, dict], movies: list[dict],
                 series_card: Callable[[dict], dict], movie_card: Callable[[dict], dict],
                 now: dt.datetime, limit: int = 20) -> list[dict]:
    """imports: Sonarr history records of imported episodes ({seriesId, date, episode: {seasonNumber, episodeNumber}})."""
    since = now - dt.timedelta(days=ARRIVED_DAYS)
    today = now.astimezone().date()
    per: dict[int, dict] = {}
    for r in imports:
        at = _date(r.get("date"))
        sid = r.get("seriesId")
        ep = r.get("episode") or {}
        if not at or at < since or sid not in series or ep.get("seasonNumber") is None:
            continue
        rec = per.setdefault(sid, {"at": at, "eps": []})
        rec["at"] = max(rec["at"], at)
        rec["eps"].append((ep["seasonNumber"], ep.get("episodeNumber") or 0))
    out: list[tuple[dt.datetime, dict]] = []
    for sid, rec in per.items():
        c = series_card(series[sid])
        code = episode_code(rec["eps"])
        if code.endswith("episodes"):
            code = code.replace("episodes", "new episodes")
        c.update(caption=f"{code} · {day_name(rec['at'].astimezone().date(), today)}", badge="NEW")
        out.append((rec["at"], c))
    for m in movies:
        at = _date((m.get("movieFile") or {}).get("dateAdded"))
        if not m.get("hasFile") or not at or at < since:
            continue
        c = movie_card(m)
        c.update(caption=f"Movie · {day_name(at.astimezone().date(), today)}", badge="NEW")
        out.append((at, c))
    out.sort(key=lambda x: x[0], reverse=True)
    return [c for _, c in out[:limit]]


MOVIE_DATES = (("digitalRelease", "digital"), ("physicalRelease", "on disc"), ("inCinemas", "in cinemas"))


def this_week(episodes: list[dict], movies: list[dict], series_card: Callable[[dict], dict],
              movie_card: Callable[[dict], dict], today: dt.date, limit: int = 30) -> list[dict]:
    """episodes: Sonarr calendar entries (includeSeries); movies: Radarr calendar entries."""
    end = today + dt.timedelta(days=WEEK_DAYS)
    per: dict[int, dict] = {}
    for e in episodes:
        at = _date(e.get("airDateUtc"))
        day = at.astimezone().date() if at else (dt.date.fromisoformat(e["airDate"]) if e.get("airDate") else None)
        s = e.get("series")
        if not day or not s or e.get("hasFile") or not (today <= day <= end) or e.get("seasonNumber") is None:
            continue
        rec = per.get(s.get("id"))
        if rec is None or day < rec["day"]:
            per[s.get("id")] = rec = {"day": day, "series": s, "eps": []}
        if day == rec["day"]:
            rec["eps"].append((e["seasonNumber"], e.get("episodeNumber") or 0))
    out: list[tuple[dt.date, int, dict]] = []
    for rec in per.values():
        c = series_card(rec["series"])
        c["caption"] = f"{day_name(rec['day'], today)} · {episode_code(rec['eps'])}"
        if rec["day"] == today:
            c["badge"] = "TODAY"
        out.append((rec["day"], 0, c))
    for m in movies:
        if m.get("hasFile"):
            continue
        soon = [(d.astimezone().date(), what) for key, what in MOVIE_DATES if (d := _date(m.get(key)))]
        soon = [(d, what) for d, what in soon if today <= d <= end]
        if not soon:
            continue
        day, what = min(soon)
        c = movie_card(m)
        c["caption"] = f"{day_name(day, today)} · {what}"
        if day == today:
            c["badge"] = "TODAY"
        out.append((day, 1, c))
    out.sort(key=lambda x: (x[0], x[1]))
    return [c for _, _, c in out[:limit]]
