import os
from datetime import datetime

try:
    from airflow.sdk import DAG
    from airflow.providers.standard.operators.python import PythonOperator
except ImportError:
    from airflow import DAG
    from airflow.operators.python import PythonOperator

from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator
from airflow.providers.snowflake.hooks.snowflake import SnowflakeHook

CSV_PATH = os.path.expanduser("~/Downloads/Airline Dataset.csv")


def upload_csv():
    hook = SnowflakeHook(snowflake_conn_id="snowflake_default")
    conn = hook.get_conn()
    try:
        conn.cursor().execute(
            f"PUT 'file://{CSV_PATH}' @DWH_DB.RAW.RAW_STAGE "
            "AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
        )
    finally:
        conn.close()


with DAG(
    dag_id="snowflake_dwh_pipeline_upload",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
) as dag:

    upload = PythonOperator(
        task_id="upload_csv",
        python_callable=upload_csv,
    )

    load_raw = SQLExecuteQueryOperator(
        task_id="load_raw",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.RAW.LOAD_RAW()",
        autocommit=True,
    )

    load_core = SQLExecuteQueryOperator(
        task_id="load_core",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.CORE.LOAD_CORE()",
        autocommit=True,
    )

    load_mart = SQLExecuteQueryOperator(
        task_id="load_mart",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.MART.LOAD_MART()",
        autocommit=True,
    )

    upload >> load_raw >> load_core >> load_mart
