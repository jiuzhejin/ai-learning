from service import find_user


def display_user(users, user_id):
    user = find_user(users, user_id)
    return user["name"]
