def page_items(items, page, size):
    offset = (page - 1) * size
    return items[offset:offset + size]
