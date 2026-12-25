
import sqlite3

from src.config import DATABASE_PATH


connection = sqlite3.connect(DATABASE_PATH)
cursor = connection.cursor()

cursor.execute("PRAGMA table_info(tasks)")
columns = [column[1] for column in cursor.fetchall()]

if "title" not in columns:
    cursor.execute("""
        ALTER TABLE tasks
        ADD COLUMN title VARCHAR(255) NOT NULL DEFAULT 'Untitled task'
    """)
    print("Added column: title")
else:
    print("Column title already exists")

if "description" not in columns:
    cursor.execute("""
        ALTER TABLE tasks
        ADD COLUMN description TEXT
    """)
    print("Added column: description")
else:
    print("Column description already exists")

connection.commit()
connection.close()

print("Migration completed.")
