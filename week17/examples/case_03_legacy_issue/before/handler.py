from service import find_user, normalize_name


def display_user(users, user_id):
    user = find_user(users, user_id)
    return user["name"]


def format_name(name):
    return normalize_name(name)
