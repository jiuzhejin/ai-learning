def find_user(users, user_id):
    return users.get(user_id)


def normalize_name(name):
    cleaned = name.strip()
    return cleaned
