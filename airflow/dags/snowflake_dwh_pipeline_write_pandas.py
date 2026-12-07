import os
from datetime import datetime

import pandas as pd

try:
    from airflow.sdk import DAG
    from airflow.providers.standard.operators.python import PythonOperator
except ImportError:
    from airflow import DAG
    from airflow.operators.python import PythonOperator

from snowflake.connector.pandas_tools import write_pandas

from dwh_common import call_procedure, csv_path, snowflake_hook

RAW_COLUMNS = [
    "ROW_ID", "PASSENGER_ID", "FIRST_NAME", "LAST_NAME", "GENDER", "AGE", "NATIONALITY",
    "AIRPORT_NAME", "AIRPORT_COUNTRY_CODE", "COUNTRY_NAME", "AIRPORT_CONTINENT",
    "CONTINENTS", "DEPARTURE_DATE", "ARRIVAL_AIRPORT", "PILOT_NAME", "FLIGHT_STATUS",
    "TICKET_TYPE", "PASSENGER_STATUS",
]

AUDIT_SQL = """
    INSERT INTO DWH_DB.AUDIT.AUDIT_LOG
      (PROCEDURE_NAME, TARGET_TABLE, ROWS_INSERTED, ROWS_UPDATED, STATUS, ERROR_MSG)
    VALUES ('WRITE_PANDAS', 'RAW_FLIGHTS', %(rows)s, 0, %(status)s, %(error)s)
"""


def read_csv(path: str) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, header=0, names=RAW_COLUMNS)
    df["SOURCE_FILE"] = os.path.basename(path)
    return df


def load_raw_write_pandas():
    hook = snowflake_hook()
    try:
        df = read_csv(csv_path())
        with hook.get_conn() as conn:
            _, _, rows, _ = write_pandas(
                conn, df, "RAW_FLIGHTS", database="DWH_DB", schema="RAW", overwrite=True,
            )
    except Exception as exc:
        hook.run(AUDIT_SQL, parameters={"rows": 0, "status": "FAILED", "error": str(exc)})
        raise
    hook.run(AUDIT_SQL, parameters={"rows": rows, "status": "SUCCESS", "error": None})


with DAG(
    dag_id="snowflake_dwh_pipeline_write_pandas",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
) as dag:

    load_raw = PythonOperator(task_id="load_raw_write_pandas", python_callable=load_raw_write_pandas)
    load_core = call_procedure("load_core", "DWH_DB.CORE.LOAD_CORE")
    load_mart = call_procedure("load_mart", "DWH_DB.MART.LOAD_MART")

    load_raw >> load_core >> load_mart
