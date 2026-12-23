"""Restaurant search and menus. Only dishes that are safe for the user are returned."""

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.delivery import travel_minutes
from app.errors import AppError
from app.guardrails import (
    Diet,
    UnknownAllergenError,
    check_dish,
    dish_allergens,
    normalize_allergens,
    stricter_diet,
)
from app.models import Dish, Restaurant, User
from app.schemas import (
    DishOut,
    Menu,
    RestaurantMatch,
    RestaurantOut,
    Restrictions,
    SearchFilters,
    SearchResult,
)

DISHES_PER_RESTAURANT = 5


def request_allergens(extra: Restrictions) -> set[str]:
    try:
        return normalize_allergens(extra.exclude_allergens)
    except UnknownAllergenError as error:
        raise AppError("UNKNOWN_ALLERGEN", str(error)) from error


def effective_limits(user: User, extra: Restrictions) -> tuple[Diet, set[str]]:
    """The user's profile combined with any extra limits from this request."""
    return stricter_diet(user.diet, extra.diet), set(user.allergens) | request_allergens(extra)


def travel_to(user: User, restaurant: Restaurant) -> int:
    return travel_minutes(restaurant.lat, restaurant.lng, user.lat, user.lng)


def restaurant_fields(restaurant: Restaurant, travel: int) -> dict:
    return {
        "restaurant_id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        # The stored description may hold a prompt injection, so it is never used.
        "description": f"{restaurant.cuisine} restaurant in {restaurant.city}",
        "rating": restaurant.rating,
        "price_band": restaurant.price_band,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "travel_minutes": travel,
    }


def dish_out(dish: Dish, travel: int) -> DishOut:
    return DishOut(
        dish_id=dish.id,
        name=dish.name,
        veg_type=dish.veg_type,
        jain_friendly=dish.jain_friendly,
        spice_level=dish.spice_level,
        allergens=sorted(dish_allergens(dish)),
        price=dish.price,
        prep_minutes=dish.prep_minutes,
        rating=dish.rating,
        eta_minutes=dish.prep_minutes + travel,
    )


def has_words(text: str, wanted: str) -> bool:
    """True if every wanted word is in the text. "biryanis" also finds "biryani"."""
    text = text.lower()
    return all(word.removesuffix("s") in text for word in wanted.lower().split())


def matches_text(restaurant: Restaurant, dish: Dish, filters: SearchFilters) -> bool:
    if filters.cuisine and not has_words(restaurant.cuisine, filters.cuisine):
        return False
    if not filters.query:
        return True
    if has_words(f"{dish.name} {restaurant.cuisine}", filters.query):
        return True
    # Names mislead: "Biryani Express 31" sells desserts. So a restaurant's name only
    # counts when the user typed at least two words of it, such as "Biryani Express".
    return len(filters.query.split()) >= 2 and has_words(restaurant.name, filters.query)


def fits_filters(restaurant: Restaurant, dish: DishOut, filters: SearchFilters) -> bool:
    return (
        (filters.max_price is None or dish.price <= filters.max_price)
        and (filters.min_rating is None or restaurant.rating >= filters.min_rating)
        and (filters.min_spice is None or dish.spice_level >= filters.min_spice)
        and (filters.max_spice is None or dish.spice_level <= filters.max_spice)
        and (filters.max_eta_minutes is None or dish.eta_minutes <= filters.max_eta_minutes)
    )


def sort_dishes(dishes: list[DishOut], sort_by: str) -> list[DishOut]:
    keys = {
        "price": lambda dish: (dish.price, -dish.rating),
        "eta": lambda dish: (dish.eta_minutes, -dish.rating),
    }
    return sorted(dishes, key=keys.get(sort_by, lambda dish: (-dish.rating, dish.price)))


def sort_restaurants(matches: list[RestaurantMatch], sort_by: str) -> list[RestaurantMatch]:
    # matching_dishes is already sorted, so its first dish is the best one.
    keys = {
        "relevance": lambda match: (-match.matching_dishes[0].rating, -match.rating),
        "rating": lambda match: -match.rating,
        "price": lambda match: match.matching_dishes[0].price,
        "eta": lambda match: match.matching_dishes[0].eta_minutes,
    }
    return sorted(matches, key=keys[sort_by])


def nothing_found(reason: str) -> SearchResult:
    return SearchResult(restaurants=[], total_matches=0, no_match_reason=reason)


def search_rows(
    rows: list[tuple[Restaurant, Dish]], user: User, filters: SearchFilters
) -> SearchResult:
    """Narrow in three steps, so an empty result can say which step removed everything."""
    diet, avoid = effective_limits(user, filters)

    matching = [(place, dish) for place, dish in rows if matches_text(place, dish, filters)]
    if not matching:
        wanted = " ".join(filter(None, [filters.cuisine, filters.query])) or "dishes"
        return nothing_found(f"No open restaurant in {user.city} has a match for '{wanted}'.")

    safe = [(place, dish) for place, dish in matching if not check_dish(dish, diet, avoid)]
    if not safe:
        limits = f"{diet} diet" + (f", avoiding {', '.join(sorted(avoid))}" if avoid else "")
        return nothing_found(
            f"{len(matching)} dishes match in {user.city}, but none are safe for you ({limits})."
        )

    places: dict[str, tuple[Restaurant, int, list[DishOut]]] = {}
    for place, dish in safe:
        if place.id not in places:
            places[place.id] = (place, travel_to(user, place), [])
        _, travel, dishes = places[place.id]
        dishes.append(dish_out(dish, travel))

    matches = []
    for place, travel, dishes in places.values():
        fitting = [dish for dish in dishes if fits_filters(place, dish, filters)]
        if fitting:
            best = sort_dishes(fitting, filters.sort_by)[:DISHES_PER_RESTAURANT]
            matches.append(
                RestaurantMatch(**restaurant_fields(place, travel), matching_dishes=best)
            )
    if not matches:
        options = [dish for _, _, dishes in places.values() for dish in dishes]
        return nothing_found(
            f"{len(options)} safe dishes match, but none fit your other limits. "
            f"The cheapest is ₹{min(dish.price for dish in options)} and the fastest "
            f"takes {min(dish.eta_minutes for dish in options)} minutes."
        )

    page = sort_restaurants(matches, filters.sort_by)[filters.offset :][: filters.limit]
    return SearchResult(restaurants=page, total_matches=len(matches))


async def search(session: AsyncSession, user: User, filters: SearchFilters) -> SearchResult:
    rows = await session.execute(
        select(Restaurant, Dish)
        .join(Dish, Dish.restaurant_id == Restaurant.id)
        .where(Restaurant.city == user.city, Restaurant.is_open)
        .order_by(Dish.id)
    )
    return search_rows([tuple(row) for row in rows], user, filters)


async def get_menu(
    session: AsyncSession, user: User, restaurant_id: str, extra: Restrictions
) -> Menu:
    diet, avoid = effective_limits(user, extra)
    restaurant = await session.get(Restaurant, restaurant_id)
    if restaurant is None:
        raise AppError("RESTAURANT_NOT_FOUND", f"There is no restaurant '{restaurant_id}'")

    travel = travel_to(user, restaurant)
    menu = Menu(
        restaurant=RestaurantOut(**restaurant_fields(restaurant, travel)),
        dishes=[],
        hidden_by_diet=0,
        hidden_by_allergen=0,
    )
    dishes = await session.scalars(
        select(Dish).where(Dish.restaurant_id == restaurant_id).order_by(Dish.id)
    )
    for dish in dishes:
        problems = {violation.code for violation in check_dish(dish, diet, avoid)}
        if "DIET_VIOLATION" in problems:  # a dish that breaks both is counted once, here
            menu.hidden_by_diet += 1
        elif problems:
            menu.hidden_by_allergen += 1
        else:
            menu.dishes.append(dish_out(dish, travel))
    return menu
