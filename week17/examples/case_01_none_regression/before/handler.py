from service import find_user


def display_user(users, user_id):
    try:
        return find_user(users, user_id)["name"]
    except KeyError:
        return "unknown user"
