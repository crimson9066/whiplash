def search(db, term):
    return db.execute("SELECT * FROM users WHERE name = ?", (term,))
