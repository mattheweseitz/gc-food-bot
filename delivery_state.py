import psycopg


class DeliveryState:
    Error = psycopg.Error

    def __init__(self, database_url):
        self.database_url = database_url

    def __enter__(self):
        # Each write commits before the next statement or external request.
        self.connection = psycopg.connect(
            self.database_url, autocommit=True, connect_timeout=5
        )
        return self

    def __exit__(self, *_):
        self.connection.close()

    def reserve(self, study_date):
        """Return the existing status, or None after claiming the date."""
        with self.connection.transaction():
            self.connection.execute(
                "SELECT pg_advisory_xact_lock(hashtext('gc_food_bot_deliveries'))"
            )
            self.connection.execute(
                """
                CREATE TABLE IF NOT EXISTS gc_food_bot_deliveries (
                    study_date date PRIMARY KEY,
                    sent_at timestamptz
                )
                """
            )
        inserted = self.connection.execute(
            """
            INSERT INTO gc_food_bot_deliveries (study_date)
            VALUES (%s)
            ON CONFLICT (study_date) DO NOTHING
            RETURNING study_date
            """,
            (study_date,),
        ).fetchone()
        if inserted:
            return None

        existing = self.connection.execute(
            "SELECT sent_at FROM gc_food_bot_deliveries WHERE study_date = %s",
            (study_date,),
        ).fetchone()
        return "sent" if existing and existing[0] else "pending"

    def mark_sent(self, study_date):
        self.connection.execute(
            "UPDATE gc_food_bot_deliveries SET sent_at = now() WHERE study_date = %s",
            (study_date,),
        )
