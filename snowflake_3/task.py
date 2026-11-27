import re

import streamlit as st

try:
    from snowflake.snowpark.context import get_active_session
    session = get_active_session()
except Exception:
    session = st.connection("snowflake").session()

IDENT = re.compile(r"^[A-Za-z_][A-Za-z0-9_$]*$")

OWNED_OBJECT_TYPES = [
    "TABLES", "VIEWS", "SEQUENCES", "STAGES",
    "FILE FORMATS", "FUNCTIONS", "PROCEDURES",
]

def valid(name: str) -> bool:
    return bool(name) and bool(IDENT.match(name))

def load_roles() -> list[str]:
    try:
        rows = session.sql("SHOW ROLES").collect()
        return sorted(r["name"] for r in rows)
    except Exception:
        return ["DEVELOPMENT"]


def get_db_owner(db: str):
    rows = session.sql(f"SHOW DATABASES LIKE '{db}'").collect()
    for r in rows:
        if r["name"].upper() == db.upper():
            return r["owner"]
    return None


def build_sql(target: str, source: str, owner: str, readonly: str) -> list[str]:
    s = []
    s.append(f"DROP DATABASE IF EXISTS {target};")
    s.append(f"CREATE DATABASE {target} CLONE {source};")

    s.append(f"GRANT USAGE ON DATABASE {target} TO ROLE {readonly};")
    s.append(f"GRANT USAGE ON ALL SCHEMAS IN DATABASE {target} TO ROLE {readonly};")
    s.append(f"GRANT USAGE ON FUTURE SCHEMAS IN DATABASE {target} TO ROLE {readonly};")
    for obj in ("TABLES", "VIEWS"):
        s.append(f"GRANT SELECT ON ALL {obj} IN DATABASE {target} TO ROLE {readonly};")
        s.append(f"GRANT SELECT ON FUTURE {obj} IN DATABASE {target} TO ROLE {readonly};")

    for obj in OWNED_OBJECT_TYPES:
        s.append(
            f"GRANT OWNERSHIP ON ALL {obj} IN DATABASE {target} "
            f"TO ROLE {owner} COPY CURRENT GRANTS;"
        )
    s.append(
        f"GRANT OWNERSHIP ON ALL SCHEMAS IN DATABASE {target} "
        f"TO ROLE {owner} COPY CURRENT GRANTS;"
    )
    s.append(
        f"GRANT OWNERSHIP ON DATABASE {target} "
        f"TO ROLE {owner} COPY CURRENT GRANTS;"
    )
    return s

st.title("Snowflake DB Clone Tool")

target = st.text_input("Target DB name", "YOUR_DB_NAME_WITH_YOUR_NAME").strip().upper()
source = st.text_input("Clone from DB", "DEV").strip().upper()

if "roles" not in st.session_state:
    st.session_state["roles"] = load_roles()
roles = st.session_state["roles"]
owner = st.selectbox(
    "Owner role", roles,
    index=roles.index("DEVELOPMENT") if "DEVELOPMENT" in roles else 0,
)
readonly = st.text_input("Read-only role", "read_only_role").strip().upper()

errors = [
    f"Niepoprawna nazwa: {label}"
    for label, value in (("Target DB", target), ("Source DB", source), ("Read-only role", readonly))
    if not valid(value)
]
if valid(target) and target == source:
    errors.append("Target DB musi różnić się od Clone from DB.")
for e in errors:
    st.error(e)

confirmed = True
if not errors:
    existing_owner = get_db_owner(target)
    if existing_owner is not None:
        st.warning(
            f"{target} already exists (owner: {existing_owner}). "
            "It will be dropped and recreated if you proceed."
        )
        confirmed = st.checkbox(f"Rozumiem, że {target} zostanie usunięta")

if st.button("Refresh SQL", disabled=bool(errors)):
    st.session_state["stmts"] = build_sql(target, source, owner, readonly)

if "stmts" in st.session_state:
    st.header("Generated SQL")
    st.subheader("Please, always check db names you set up!")
    st.code("\n".join(st.session_state["stmts"]), language="sql")

    if st.button("Execute SQL", disabled=bool(errors) or not confirmed):
        progress = st.empty()
        for i, stmt in enumerate(st.session_state["stmts"], start=1):
            try:
                session.sql(stmt).collect()
                progress.info(f"{i}/{len(st.session_state['stmts'])} OK: {stmt}")
            except Exception as exc:
                st.error(f"Błąd w poleceniu:\n{stmt}\n\n{exc}")
                break
        else:
            st.success(f"Gotowe: baza {target} utworzona jako klon {source}.")