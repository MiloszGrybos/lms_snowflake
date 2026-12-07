import re

import streamlit as st
from snowflake.snowpark.exceptions import SnowparkSessionException, SnowparkSQLException

try:
    from snowflake.snowpark.context import get_active_session
    session = get_active_session()
except SnowparkSessionException:
    session = st.connection("snowflake").session()

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")
PLAIN_IDENT = re.compile(r"^[A-Z_][A-Z0-9_$]*$")

READ_TYPES = ["TABLES", "VIEWS", "MATERIALIZED VIEWS", "DYNAMIC TABLES"]

BULK_OWNED_TYPES = [
    "TABLES", "EXTERNAL TABLES", "DYNAMIC TABLES", "VIEWS", "MATERIALIZED VIEWS",
    "SEQUENCES", "STAGES", "FILE FORMATS", "FUNCTIONS", "PROCEDURES",
    "STREAMS", "TASKS",
]

SINGLE_OWNED_TYPES = {
    "PIPES": "PIPE",
    "ROW ACCESS POLICIES": "ROW ACCESS POLICY",
    "MASKING POLICIES": "MASKING POLICY",
    "TAGS": "TAG",
}


def valid(name: str) -> bool:
    return bool(name) and bool(IDENT.match(name))


def ident(name: str) -> str:
    return name if PLAIN_IDENT.match(name) else '"' + name.replace('"', '""') + '"'


def tmp_name(target: str) -> str:
    return f"{target}_CLONE_TMP"


def show(sql: str) -> list:
    try:
        return session.sql(sql).collect()
    except SnowparkSQLException as exc:
        st.error(f"`{sql}` failed - check connection and privileges of the current role.\n\n{exc}")
        st.stop()


def single_owned_objects(db: str) -> list[tuple[str, str]]:
    return [
        (singular, f"{ident(r['schema_name'])}.{ident(r['name'])}")
        for plural, singular in SINGLE_OWNED_TYPES.items()
        for r in show(f"SHOW {plural} IN DATABASE {ident(db)}")
    ]


def build_plan(target: str, source: str, owner: str, readonly: str, target_exists: bool) -> dict:
    db, tmp, own, ro = ident(target), ident(tmp_name(target)), ident(owner), ident(readonly)

    create = [f"CREATE DATABASE {tmp} CLONE {ident(source)}"]

    grants = [
        f"GRANT USAGE ON DATABASE {tmp} TO ROLE {ro}",
        f"GRANT USAGE ON ALL SCHEMAS IN DATABASE {tmp} TO ROLE {ro}",
    ]
    for obj in READ_TYPES:
        grants.append(f"GRANT SELECT ON ALL {obj} IN DATABASE {tmp} TO ROLE {ro}")
    for obj in BULK_OWNED_TYPES:
        grants.append(f"GRANT OWNERSHIP ON ALL {obj} IN DATABASE {tmp} TO ROLE {own} COPY CURRENT GRANTS")
    for singular, name in single_owned_objects(source):
        grants.append(f"GRANT OWNERSHIP ON {singular} {tmp}.{name} TO ROLE {own} COPY CURRENT GRANTS")
    grants.append(f"GRANT OWNERSHIP ON ALL SCHEMAS IN DATABASE {tmp} TO ROLE {own} COPY CURRENT GRANTS")

    if target_exists:
        publish = [f"ALTER DATABASE {db} SWAP WITH {tmp}", f"DROP DATABASE {tmp}"]
    else:
        publish = [f"ALTER DATABASE {tmp} RENAME TO {db}"]
    publish.append(f"GRANT OWNERSHIP ON DATABASE {db} TO ROLE {own} COPY CURRENT GRANTS")

    return {"create": create, "grants": grants, "publish": publish}


def render(plan: dict) -> str:
    return "\n".join(f"{sql};" for sql in plan["create"] + plan["grants"] + plan["publish"])


def execute(statements: list[str], progress) -> bool:
    for sql in statements:
        try:
            session.sql(sql).collect()
        except SnowparkSQLException as exc:
            st.error(f"Failed:\n{sql}\n\n{exc}")
            return False
        progress.info(f"OK: {sql}")
    return True


st.title("Snowflake DB Clone Tool")

roles = sorted(r["name"] for r in show("SHOW ROLES"))
databases = {r["name"]: r["owner"] for r in show("SHOW DATABASES")}
db_names = sorted(databases)

target = st.text_input("Target DB name", "YOUR_DB_NAME_WITH_YOUR_NAME").strip().upper()
source = st.selectbox(
    "Clone from DB", db_names,
    index=db_names.index("DEV") if "DEV" in db_names else None,
    placeholder="Choose database",
)
owner = st.selectbox(
    "Owner role", roles,
    index=roles.index("DEVELOPMENT") if "DEVELOPMENT" in roles else None,
    placeholder="Choose role",
)
readonly = st.selectbox(
    "Read-only role", roles,
    index=roles.index("READ_ONLY_ROLE") if "READ_ONLY_ROLE" in roles else None,
    placeholder="Choose role",
)

errors = []
if not valid(target):
    errors.append("Invalid Target DB name.")
if not (source and owner and readonly):
    errors.append("Choose source database, owner role and read-only role.")
if target == source:
    errors.append("Target DB must be different from Clone from DB.")
if tmp_name(target) in databases:
    errors.append(f"{tmp_name(target)} exists (left by a failed run?) - check and drop it manually.")
for e in errors:
    st.error(e)

target_exists = target in databases
confirmed = True
if not errors and target_exists:
    st.warning(
        f"{target} already exists (owner: {databases[target]}). "
        "It will be replaced if you proceed."
    )
    confirmed = st.checkbox(f"I understand that {target} will be replaced")

params = (target, source, owner, readonly, target_exists)

if st.button("Refresh SQL", disabled=bool(errors)):
    st.session_state["plan"] = build_plan(*params)
    st.session_state["plan_params"] = params

if "plan" in st.session_state:
    plan = st.session_state["plan"]
    planned_target, planned_source = st.session_state["plan_params"][:2]
    stale = st.session_state["plan_params"] != params

    st.header("Generated SQL")
    st.subheader("Please, always check db names you set up!")
    st.code(render(plan), language="sql")
    if stale:
        st.warning("Inputs changed since the SQL was generated - click Refresh SQL.")

    if st.button("Execute SQL", disabled=bool(errors) or stale or not confirmed):
        progress = st.empty()
        if not execute(plan["create"], progress):
            st.stop()
        if not execute(plan["grants"], progress):
            session.sql(f"DROP DATABASE IF EXISTS {ident(tmp_name(planned_target))}").collect()
            st.warning(f"Temporary clone dropped, {planned_target} was not changed.")
            st.stop()
        if execute(plan["publish"], progress):
            st.success(f"Done: {planned_target} created as a clone of {planned_source}.")
