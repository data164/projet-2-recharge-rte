#!/bin/bash
# One PostgreSQL server for the warehouse and for Airflow, to save memory. Two separate databases.
set -e
psql -v ON_ERROR_STOP=1 -U "$POSTGRES_USER" -d "$POSTGRES_DB" -c "CREATE DATABASE airflow"
