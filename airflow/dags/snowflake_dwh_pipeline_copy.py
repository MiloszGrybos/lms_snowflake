from datetime import datetime

try:
    from airflow.sdk import DAG
    from airflow.providers.standard.operators.python import PythonOperator
except ImportError:
    from airflow import DAG
    from airflow.operators.python import PythonOperator

from dwh_common import call_procedure, csv_path, snowflake_hook


def upload_csv():
    snowflake_hook().run(
        f"PUT 'file://{csv_path()}' @DWH_DB.RAW.RAW_STAGE AUTO_COMPRESS=FALSE OVERWRITE=TRUE"
    )


with DAG(
    dag_id="snowflake_dwh_pipeline_copy",
    start_date=datetime(2024, 1, 1),
    schedule=None,
    catchup=False,
) as dag:

    upload = PythonOperator(task_id="upload_csv", python_callable=upload_csv)
    load_raw = call_procedure("load_raw", "DWH_DB.RAW.LOAD_RAW")
    load_core = call_procedure("load_core", "DWH_DB.CORE.LOAD_CORE")
    load_mart = call_procedure("load_mart", "DWH_DB.MART.LOAD_MART")

    upload >> load_raw >> load_core >> load_mart
