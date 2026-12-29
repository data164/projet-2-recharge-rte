FROM apache/airflow:3.4.1-python3.12
# dbt has its own environment, so its libraries cannot break those of Airflow
COPY requirements-dbt.txt /tmp/requirements-dbt.txt
RUN python -m venv /home/airflow/dbt && /home/airflow/dbt/bin/pip install --no-cache-dir -r /tmp/requirements-dbt.txt
ENV DBT=/home/airflow/dbt/bin/dbt PYTHONDONTWRITEBYTECODE=1
