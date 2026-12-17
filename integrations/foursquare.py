import os

import httpx


def search(query, radius=2000, near=None):
    key = os.getenv("FOURSQUARE_API_KEY")
    if not key:
        return "Live discovery needs a Foursquare API key."
    try:
        params = {
            "query": query,
            "radius": max(1, min(100000, int(radius))),
            "limit": 5,
            "fields": "name,categories,location,distance,rating",
        }
        if near:
            params["near"] = near
        else:
            lat = float(os.getenv("HOTEL_LATITUDE") or 40.758)
            lon = float(os.getenv("HOTEL_LONGITUDE") or -73.9855)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                return "Check the hotel coordinates."
            params["ll"] = f"{lat},{lon}"
        r = httpx.get(
            "https://places-api.foursquare.com/places/search",
            headers={
                "Authorization": f"Bearer {key}",
                "X-Places-Api-Version": "2025-06-17",
            },
            params=params,
            timeout=10,
        )
        if r.status_code == 429:
            return "Foursquare rate limit reached. Please try again later."
        if r.status_code in (401, 403):
            return "Check Foursquare credentials and field permissions."
        rows = r.raise_for_status().json()["results"]
        if not isinstance(rows, list):
            raise TypeError
        lines = []
        for p in rows:
            if not isinstance(p.get("name"), str):
                continue
            fields = [
                p["name"],
                ((p.get("categories") or [{}])[0]).get("name"),
                (p.get("location") or {}).get("formatted_address"),
            ]
            if p.get("distance") is not None:
                fields.append(f"{p['distance']} m")
            if p.get("rating") is not None:
                fields.append(f"Rating {p['rating']}")
            lines.append(" · ".join(filter(None, fields)))
        if rows and not lines:
            raise ValueError
        return (
            "Foursquare\n" + "\n\n".join(lines) if lines else "No nearby matches found."
        )
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        return "Live places are unavailable. Please try again later."
