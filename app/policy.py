def can_edit_post(user, post):
    return post.author_id == user.id


def can_delete_post(user, post):
    return post.author_id == user.id or user.role == "admin"


def can_edit_comment(user, comment):
    return comment.author_id == user.id


def can_delete_comment(user, comment):
    return comment.author_id == user.id or user.role == "admin"
