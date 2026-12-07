import os

from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator
from airflow.providers.snowflake.hooks.snowflake import SnowflakeHook

CONN_ID = "snowflake_default"
ETL_ROLE = "ETL_ROLE"


def csv_path() -> str:
    return os.environ.get("AIRLINE_CSV_PATH", os.path.expanduser("~/Downloads/Airline Dataset.csv"))


def snowflake_hook() -> SnowflakeHook:
    return SnowflakeHook(snowflake_conn_id=CONN_ID, role=ETL_ROLE)


def call_procedure(task_id: str, procedure: str) -> SQLExecuteQueryOperator:
    return SQLExecuteQueryOperator(
        task_id=task_id,
        conn_id=CONN_ID,
        hook_params={"role": ETL_ROLE},
        sql=f"CALL {procedure}()",
        autocommit=True,
    )
