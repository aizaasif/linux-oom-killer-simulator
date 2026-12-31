"""Create the SQLite database and table. Safe to run more than once."""

from oom_sim.database import EventDatabase

if __name__ == "__main__":
    print(f"Database ready: {EventDatabase().path}")
