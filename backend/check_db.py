import psycopg2

conn = psycopg2.connect(host='127.0.0.1', port=5432, user='postgres', password='112211', dbname='postgres')
conn.autocommit = True
cur = conn.cursor()

# Check if fooddelivery DB exists
cur.execute("SELECT 1 FROM pg_database WHERE datname='fooddelivery'")
exists = cur.fetchone()
print(f"DB 'fooddelivery' exists: {exists is not None}")

if not exists:
    print("Creating database 'fooddelivery'...")
    cur.execute("CREATE DATABASE fooddelivery")
    print("Database created.")

# Connect to fooddelivery and check PostGIS
conn.close()
conn = psycopg2.connect(host='127.0.0.1', port=5432, user='postgres', password='112211', dbname='fooddelivery')
conn.autocommit = True
cur = conn.cursor()

cur.execute("SELECT 1 FROM pg_extension WHERE extname='postgis'")
postgis = cur.fetchone()
print(f"PostGIS extension: {postgis is not None}")

if not postgis:
    print("Creating PostGIS extension...")
    cur.execute("CREATE EXTENSION postgis")
    print("PostGIS extension created.")

conn.close()
print("Done - database ready!")
