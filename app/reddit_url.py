from urllib.parse import urlencode

VALID_SORTS = {"best", "hot", "new", "top", "rising"}
VALID_TIMES = {"day", "week", "month", "year", "all"}


def normalize_sort(sort: str) -> str:
    return sort if sort in VALID_SORTS else "best"


def normalize_time(time_range: str) -> str:
    return time_range if time_range in VALID_TIMES else "all"


def build_reddit_url(target_type: str, name: str, sort: str = "best", time_range: str = "all") -> str:
    sort = normalize_sort(sort)
    time_range = normalize_time(time_range)

    base = "https://www.reddit.com"

    if target_type == "user":
        root = f"{base}/user/{name}/submitted"

        # Reddit user pages are less stable than subreddit pages.
        # The path /submitted/top/ can produce false 404 pages.
        # Query parameters are more reliable for user profiles.
        if sort == "new":
            return f"{root}/?{urlencode({'sort': 'new'})}"
        if sort == "top":
            return f"{root}/?{urlencode({'sort': 'top', 't': time_range})}"
        if sort == "hot":
            return f"{root}/?{urlencode({'sort': 'hot'})}"
        if sort == "rising":
            return f"{root}/?{urlencode({'sort': 'rising'})}"
        return f"{root}/"

    root = f"{base}/r/{name}"

    if sort == "new":
        return f"{root}/new/"
    if sort == "top":
        return f"{root}/top/?{urlencode({'t': time_range})}"
    if sort == "hot":
        return f"{root}/hot/"
    if sort == "rising":
        return f"{root}/rising/"
    return f"{root}/"
