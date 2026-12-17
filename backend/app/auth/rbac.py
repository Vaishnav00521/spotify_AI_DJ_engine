ROLE_RANK: dict[str, int] = {"listener": 0, "co_dj": 1, "host": 2, "admin": 3}


def role_rank(role: str) -> int:
    return ROLE_RANK.get(role, -1)


def has_at_least(role: str, minimum: str) -> bool:
    return role_rank(role) >= role_rank(minimum) and role_rank(minimum) >= 0


def effective_role(global_role: str, lounge_role: str | None) -> str | None:
    if global_role == "admin":
        return "admin"
    return lounge_role
