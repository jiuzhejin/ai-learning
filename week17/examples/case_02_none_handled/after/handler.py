from service import find_user


def display_user(users, user_id):
    user = find_user(users, user_id)
    if user is None:
        return "unknown user"
    return user["name"]
