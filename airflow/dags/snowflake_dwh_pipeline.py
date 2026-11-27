from datetime import datetime

try:
    from airflow.sdk import DAG        # Airflow 3
except ImportError:
    from airflow import DAG            # Airflow 2

from airflow.providers.common.sql.operators.sql import SQLExecuteQueryOperator

with DAG(
    dag_id="snowflake_dwh_pipeline",
    start_date=datetime(2024, 1, 1),
    schedule=None,        # uruchamiany ręcznie; można zmienić na "@daily"
    catchup=False,
) as dag:

    load_raw = SQLExecuteQueryOperator(
        task_id="load_raw",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.RAW.LOAD_RAW()",
	autocommit=True
    )

    load_core = SQLExecuteQueryOperator(
        task_id="load_core",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.CORE.LOAD_CORE()",
    	autocommit=True
	)

    load_mart = SQLExecuteQueryOperator(
        task_id="load_mart",
        conn_id="snowflake_default",
        sql="CALL DWH_DB.MART.LOAD_MART()",
    	autocommit=True
	)

    load_raw >> load_core >> load_mart
