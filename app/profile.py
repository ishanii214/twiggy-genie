"""The user profile: what it may contain, and how input is cleaned up."""

from pydantic import BaseModel, Field, field_validator

from app.guardrails import Diet, normalize_allergens

# The average position of each city's restaurants in data/restaurants.json.
CITY_CENTERS = {
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Mumbai": (19.0590, 72.8782),
    "Pune": (18.5116, 73.8745),
}
CITY_ALIASES = {
    "bangalore": "Bengaluru",
    "bombay": "Mumbai",
    "madras": "Chennai",
    "new delhi": "Delhi",
}


class Profile(BaseModel):
    city: str
    address: str | None = Field(default=None, max_length=300)
    diet: Diet
    allergens: list[str] = Field(default=[], max_length=20)
    default_budget: int = Field(default=500, gt=0, le=100_000)

    @field_validator("city")
    @classmethod
    def known_city(cls, value: str) -> str:
        key = value.strip().lower()
        city = CITY_ALIASES.get(key, key.title())
        if city not in CITY_CENTERS:
            raise ValueError(f"Unknown city. Use one of: {', '.join(CITY_CENTERS)}")
        return city

    @field_validator("allergens")
    @classmethod
    def known_allergens(cls, value: list[str]) -> list[str]:
        return sorted(normalize_allergens(value))

    def user_columns(self) -> dict:
        """The profile as columns of the users table."""
        lat, lng = CITY_CENTERS[self.city]
        return {
            "city": self.city,
            "address_text": self.address or f"{self.city} city centre",
            "lat": lat,
            "lng": lng,
            "diet": self.diet,
            "allergens": self.allergens,
            "default_budget": self.default_budget,
        }
