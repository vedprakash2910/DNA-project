"""Repository layer: the ONLY place that contains SQL.

Each function takes an open connection (`conn`) from `utils.database.get_connection`
and runs one parameterized query. Repositories know nothing about HTTP, users'
permissions or error messages; services decide those and call repositories.
Passing the same `conn` to several repository calls makes them one transaction.
"""
