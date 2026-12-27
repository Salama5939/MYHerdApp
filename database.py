import streamlit as st
import psycopg2
from psycopg2.extras import RealDictCursor
import pandas as pd  # type: ignore[reportMissingModuleSource]
import os
from datetime import datetime, date, timedelta
import importlib
from supabase import Client, create_client  # type: ignore[reportMissingImports]
import re
from typing import Dict, Iterable, List, Optional, Tuple

# 1. Try to get values from st.secrets (Local/Streamlit Cloud)
# 2. If that fails, try to get values from Render Environment Variables (os.environ)
url = st.secrets.get("SUPABASE_URL") or os.environ.get("SUPABASE_URL")
key = st.secrets.get("SUPABASE_KEY") or os.environ.get("SUPABASE_KEY")

if not url or not key:
    st.error(
        "🚨 Configuration Error: SUPABASE_URL or SUPABASE_KEY not found in secrets or environment!"
    )
    st.stop()

supabase: Client = create_client(url, key)


def create_connection():
    """Establishes a connection to the Cloud PostgreSQL database."""
    conn_str = st.secrets["CONNECTION_STRING"]
    conn = psycopg2.connect(conn_str)
    with conn.cursor() as cursor:
        cursor.execute("SET search_path TO public;")
    return conn


def init_db():
    """Initializes database tables in the public schema."""
    conn = create_connection()
    cursor = conn.cursor()
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.herd (
            tag_no TEXT PRIMARY KEY,
            category TEXT NOT NULL,
            status TEXT NOT NULL,
            birth_date TEXT,
            registration_date TEXT NOT NULL,
            purchase_price REAL,
            comments TEXT
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.birth_records (
            id SERIAL PRIMARY KEY,
            ewe_tag_no TEXT NOT NULL,
            birth_date TEXT NOT NULL,
            lambs_count INTEGER NOT NULL,
            foster_ewe_tag TEXT,
            comments TEXT,
            FOREIGN KEY (ewe_tag_no) REFERENCES public.herd(tag_no) ON DELETE CASCADE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.weight_logs (
            id SERIAL PRIMARY KEY,
            tag_no TEXT NOT NULL,
            weight_kg REAL NOT NULL,
            feed_consumed_since_last_kg REAL DEFAULT 0.0,
            weigh_date DATE NOT NULL, -- Modified to DATE type for consistency
            comments TEXT,
            entry_date DATE NOT NULL, -- Added entry_date to track when the log was entered
            feed_cost REAL DEFAULT 0.0, -- Added feed_cost to track the cost of feed consumed
            FOREIGN KEY (tag_no) REFERENCES public.herd(tag_no) ON DELETE CASCADE
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.inventory (
            item_name TEXT PRIMARY KEY,
            quantity_kg REAL NOT NULL DEFAULT 0.0,
            reorder_level_kg REAL NOT NULL DEFAULT 100.0,
            cost_per_kg REAL NOT NULL DEFAULT 0.0,
            is_active INTEGER NOT NULL DEFAULT 1
        );
    """)
    cursor.execute("""
        CREATE TABLE IF NOT EXISTS public.feed_recipes (
            recipe_type TEXT PRIMARY KEY CHECK(recipe_type IN ('Fattening', 'General Herd')),
            calculated_mix_cost_per_kg REAL NOT NULL DEFAULT 0.0,
            recipe_breakdown TEXT DEFAULT ''
        );
    """)
    conn.commit()
    cursor.close()
    conn.close()


def initialize_db():
    """Alias for app.py compatibility."""
    init_db()


@st.cache_data(ttl=60)  # This stores the data in memory for 60 seconds
def get_table_data(table_name):
    """Retrieves records using public schema."""
    conn = create_connection()
    query = f"SELECT * FROM public.{table_name}"
    try:
        with conn.cursor() as cursor:
            cursor.execute(query)
            rows = cursor.fetchall()
            columns = (
                [desc[0] for desc in cursor.description] if cursor.description else []
            )
            df = pd.DataFrame(rows, columns=columns)
    except Exception:
        df = pd.DataFrame()
    finally:
        conn.close()
    return df


def execute_custom_query(query, params=(), is_select=True):
    """Executes SQL safely."""
    conn = create_connection()
    try:
        with conn:
            with conn.cursor() as cursor:
                cursor.execute(query, params)
                if is_select:
                    data = cursor.fetchall()
                    colnames = (
                        [desc[0] for desc in cursor.description]
                        if cursor.description
                        else []
                    )
                    return pd.DataFrame(data, columns=colnames)
                else:
                    conn.commit()
                    return True
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        conn.close()


# -------------------------------------------------------------------------
# FLEXIBLE MODULE BINDINGS REQUIRED BY APP.PY
# -------------------------------------------------------------------------


def add_animal(tag_no, category, status, birth_date, reg_date, price, comments=""):
    """Inserts a new sheep into the herd registry table with an optional comment parameter."""
    query = """
        INSERT INTO herd (tag_no, category, status, birth_date, registration_date, purchase_price, comments)
        VALUES (%s, %s, %s, %s, %s, %s, %s)
    """
    execute_custom_query(
        query,
        (tag_no, category, status, birth_date, reg_date, price, comments),
        is_select=False,
    )


def update_animal_category(tag_no, new_category):
    """Updates the classification bucket of a specific animal ID."""
    query = "UPDATE herd SET category = %s WHERE tag_no = %s"
    execute_custom_query(query, (new_category, tag_no), is_select=False)


def register_birth_and_update_herd(
    ewe_tag, birth_date, count, foster_val, comments, lambs_list
):
    """
    lambs_list: A list of dictionaries, e.g.,
    [{'tag': '123', 'cat': 'Small - Male'}, {'tag': '124', 'cat': 'Small - Female'}]
    """
    conn = get_supabase_connection()
    cur = conn.cursor()
    try:
        # 1. Update Mother status
        cur.execute(
            "UPDATE public.herd SET category = 'Ewe' WHERE tag_no = %s", (ewe_tag,)
        )

        # 2. Insert Birth Record (Store all tags in comments or a new field)
        tags_str = ", ".join([l["tag"] for l in lambs_list])
        sql_birth = """
        INSERT INTO public.birth_records (ewe_tag_no, birth_date, lambs_count, foster_ewe_tag, comments, newborn_tag)
        VALUES (%s, %s, %s, %s, %s, %s)
        """
        cur.execute(
            sql_birth, (ewe_tag, birth_date, count, foster_val, comments, tags_str)
        )

        # 3. Create New Lamb Entries (Loop through all lambs)
        sql_lamb = """
        INSERT INTO public.herd (tag_no, category, status, birth_date, registration_date)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (tag_no) DO NOTHING
        """
        for lamb in lambs_list:
            cur.execute(
                sql_lamb,
                (lamb["tag"], lamb["cat"], "Active/Healthy", birth_date, birth_date),
            )

        conn.commit()
    except Exception as e:
        conn.rollback()
        raise e
    finally:
        cur.close()
        conn.close()


def log_growth_metrics_advanced(
    tag_no, weight, feed_kg, feed_cost, weigh_date, comments
):
    """
    Inserts a new growth record including feed consumption and cost.
    Ensures feed_kg maps to feed_consumed_since_last_kg column.
    """
    query = """
        INSERT INTO weight_logs (
            tag_no, 
            weight_kg, 
            feed_consumed_since_last_kg, 
            feed_cost, 
            weigh_date, 
            comments,
            entry_date
        ) VALUES (%s, %s, %s, %s, %s, %s, %s);
    """
    entry_date = datetime.now().date()
    params = (tag_no, weight, feed_kg, feed_cost, weigh_date, comments, entry_date)
    execute_custom_query(query, params, is_select=False)


def insert_weight_log(
    tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date
):
    """Inserts a weight log row with explicit entry_date."""
    query = """
        INSERT INTO weight_logs (tag_no, weight_kg, feed_consumed_since_last_kg, feed_cost, weigh_date, comments, entry_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s);
    """
    params = (tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date)
    execute_custom_query(query, params, is_select=False)


def update_weight_log(
    log_id, tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date
):
    """Updates an existing weight log row by id."""
    query = """
        UPDATE weight_logs 
        SET tag_no = %s, weight_kg = %s, feed_consumed_since_last_kg = %s, 
            feed_cost = %s, weigh_date = %s, comments = %s, entry_date = %s
        WHERE id = %s;
    """
    params = (
        tag_no,
        weight_kg,
        feed_kg,
        feed_cost,
        weigh_date,
        comments,
        entry_date,
        log_id,
    )
    execute_custom_query(query, params, is_select=False)


def sell_or_slaughter_animal(tag_no, structural_status, sale_price=None, date_str=None):
    """Modifies an animal status and updates financial records dynamically."""
    if sale_price is not None and float(sale_price) > 0:
        query = """
            UPDATE herd 
            SET status = %s, sale_price = %s, sale_date = %s 
            WHERE tag_no = %s
        """
        execute_custom_query(
            query, (structural_status, sale_price, date_str, tag_no), is_select=False
        )
    else:
        query = "UPDATE herd SET status = %s WHERE tag_no = %s"
        execute_custom_query(query, (structural_status, tag_no), is_select=False)


# -------------------------------------------------------------------------
# CORE PARAMETER CALCULATOR LOGIC (Dynamic Serialized System Engine)
# -------------------------------------------------------------------------


def adjust_inventory_stock_advanced(item_name, amount_kg, cost_per_kg):
    """Safely adjusts raw ingredient balances matching the strict layout."""
    conn = create_connection()
    cursor = conn.cursor()
    cursor.execute(
        "SELECT quantity_kg FROM inventory WHERE item_name = %s", (item_name,)
    )
    row = cursor.fetchone()

    if row:
        new_qty = max(0.0, float(row[0]) + float(amount_kg))
        cursor.execute(
            """
            UPDATE inventory 
            SET quantity_kg = %s, cost_per_kg = %s 
            WHERE item_name = %s
        """,
            (new_qty, float(cost_per_kg), item_name),
        )
    else:
        cursor.execute(
            """
            INSERT INTO inventory (item_name, quantity_kg, reorder_level_kg, cost_per_kg, is_active) 
            VALUES (%s, %s, 100.0, %s, 1)
        """,
            (item_name, max(0.0, float(amount_kg)), float(cost_per_kg)),
        )

    conn.commit()
    conn.close()


def save_feed_recipe_advanced(recipe_type, breakdown_string, calculated_cost):
    """
    Saves advanced dynamic configurations using text-serialized breakdowns.
    Ensures that any inventory item is captured and can be parsed natively by app.py.
    """
    conn = create_connection()
    cursor = conn.cursor()

    cursor.execute(
        """
        INSERT INTO feed_recipes (recipe_type, calculated_mix_cost_per_kg, recipe_breakdown)
        VALUES (%s, %s, %s)
        ON CONFLICT(recipe_type) DO UPDATE SET
            calculated_mix_cost_per_kg = excluded.calculated_mix_cost_per_kg,
            recipe_breakdown = excluded.recipe_breakdown
    """,
        (
            recipe_type,
            float(calculated_cost),
            breakdown_string,
        ),
    )

    conn.commit()
    conn.close()


def get_supabase_connection():
    """Establishes a direct, secure connection to the cloud Supabase PostgreSQL database."""
    conn_str = st.secrets["CONNECTION_STRING"]
    return psycopg2.connect(conn_str)


def verify_user_login(username, password):
    """Checks the cloud app_users table to validate login credentials."""
    try:
        conn = get_supabase_connection()
        cursor = conn.cursor()

        cursor.execute(
            "SELECT username, user_role FROM app_users WHERE username = %s AND password_hash = %s AND is_active = True;",
            (username, password),
        )
        user = cursor.fetchone()

        cursor.close()
        conn.close()
        return user
    except Exception as e:
        st.error(f"Database connection error: {e}")
        return None


def log_system_activity(
    username, action_type, target_table, record_identifier, context_details
):
    """Automatically writes a security track log line to the online system_audit_logs table."""
    try:
        conn = get_supabase_connection()
        cursor = conn.cursor()

        cursor.execute(
            """INSERT INTO system_audit_logs (username, action_type, target_table, record_identifier, context_details)
               VALUES (%s, %s, %s, %s, %s);""",
            (username, action_type, target_table, record_identifier, context_details),
        )

        conn.commit()
        cursor.close()
        conn.close()
    except Exception as e:
        print(f"Failed to write audit log: {e}")


def update_single_record(table_name, pk_column, pk_value, target_column, new_value):
    """Safely updates a single specific cell in the cloud database without destroying table structure."""
    query = f"UPDATE {table_name} SET {target_column} = %s WHERE {pk_column} = %s"
    execute_custom_query(query, (new_value, pk_value), is_select=False)


def draw_home_button():
    """Renders a consistent 'Return to Dashboard' button."""
    if st.button("⬅️ Return to Control Room"):
        st.switch_page("Dashboard.py")


def update_table_record(table_name, key_column, record_id, column_name, new_value):
    """Updates a record using a dynamic key column."""
    conn = get_supabase_connection()
    cur = conn.cursor()
    query = f"UPDATE public.{table_name} SET {column_name} = %s WHERE {key_column} = %s"
    cur.execute(query, (new_value, record_id))
    conn.commit()
    cur.close()
    conn.close()


def delete_table_record(table_name, key_column, record_id):
    """Deletes a record using a dynamic key column."""
    conn = get_supabase_connection()
    cur = conn.cursor()
    query = f"DELETE FROM public.{table_name} WHERE {key_column} = %s"
    cur.execute(query, (record_id,))
    conn.commit()
    cur.close()
    conn.close()


def log_warehouse_movement(
    item_name, quantity_shift, unit_cost, received_date, comments
):
    """
    Transactional function: Updates inventory balance AND logs history.
    """
    with get_supabase_connection() as conn:
        with conn.cursor() as cur:
            try:
                sql_log = """
                    INSERT INTO inventory_logs (item_name, quantity_change, received_date, comments)
                    VALUES (%s, %s, %s, %s);
                """
                cur.execute(
                    sql_log, (item_name, quantity_shift, received_date, comments)
                )

                sql_update = """
                    UPDATE inventory 
                    SET quantity_kg = quantity_kg + %s,
                        cost_per_kg = %s
                    WHERE item_name = %s;
                """
                cur.execute(sql_update, (quantity_shift, unit_cost, item_name))

                conn.commit()
                return True
            except Exception as e:
                conn.rollback()
                raise e


def draw_header_navigation():
    """Draws the Home and Report buttons side-by-side."""
    col1, col2 = st.columns([1, 1])
    with col1:
        if st.button("🏠 Control Room"):
            st.switch_page("Dashboard.py")
    with col2:
        if st.button("📊 Performance Report"):
            st.switch_page("7_📈_Performance_Report.py")


def get_excluded_statuses():
    """Returns the list of statuses that should be excluded from active herd counts."""
    return ["Died", "Slaughtered", "Sold", "Zakate", "Donate", "LostTag#"]


def is_active(status):
    """Utility to check if an animal is active."""
    return status not in get_excluded_statuses()


# ==========================================
# CUSTOMER & CUTTING ORDERS HELPERS
# ==========================================


def get_or_create_customer(supabase, name, mobile, address, contact_name):
    """Checks if a customer exists by mobile number. If yes, returns their ID. If no, creates them."""
    try:
        response = (
            supabase.table("customers")
            .select("customer_id")
            .eq("mobile_number", mobile)
            .execute()
        )
        if response.data and len(response.data) > 0:
            return response.data[0]["customer_id"]

        new_customer = {
            "customer_name": name,
            "mobile_number": mobile,
            "address": address,
            "contact_name": contact_name,
        }
        insert_res = supabase.table("customers").insert(new_customer).execute()
        if insert_res.data:
            return insert_res.data[0]["customer_id"]
    except Exception as e:
        print(f"Error in get_or_create_customer: {e}")
    return None


def save_cutting_order(
    supabase,
    customer_id,
    delivery_datetime,
    target_box_weight,
    special_instructions,
    parts_dict,
):
    """Saves a new cutting order along with the 12-part checklist booleans."""
    try:
        order_data = {
            "customer_id": customer_id,
            "delivery_datetime": str(delivery_datetime),
            "target_box_weight_kg": target_box_weight,
            "special_instructions": special_instructions,
            "status": "Pending",
            **parts_dict,
        }
        response = supabase.table("cutting_orders").insert(order_data).execute()
        return response.data is not None
    except Exception as e:
        print(f"Error in save_cutting_order: {e}")
        return False


# ==========================================
# BUTCHER & PERFORMANCE HELPERS
# ==========================================


def get_all_butchers(supabase):
    """Fetches all active butchers from the database."""
    try:
        response = (
            supabase.table("butchers").select("*").eq("is_active", True).execute()
        )
        return response.data if response.data else []
    except Exception as e:
        print(f"Error fetching butchers: {e}")
        return []


def log_butcher_performance(
    supabase,
    butcher_id,
    order_id,
    work_date,
    shift_hours,
    task_role,
    units_completed,
    notes,
):
    """Logs daily or hourly butcher performance metrics."""
    try:
        log_data = {
            "butcher_id": butcher_id,
            "order_id": order_id if order_id else None,
            "work_date": str(work_date),
            "shift_hours": shift_hours,
            "task_role": task_role,
            "units_completed": units_completed,
            "performance_notes": notes,
        }
        response = supabase.table("butcher_performance_logs").insert(log_data).execute()
        return response.data is not None
    except Exception as e:
        print(f"Error logging butcher performance: {e}")
        return False


def get_all_cutting_orders(supabase):
    """Fetches all cutting orders."""
    try:
        response = (
            supabase.table("cutting_orders")
            .select("*")
            .order("created_at", desc=True)
            .limit(20)
            .execute()
        )
        return response.data if response.data else []
    except Exception as e:
        print(f"Error fetching cutting orders: {e}")
        return []


def get_customers_lookup(supabase):
    """Fetches a dictionary map of customers for quick lookup."""
    try:
        response = (
            supabase.table("customers")
            .select("customer_id, customer_name, mobile_number")
            .execute()
        )
        return {c["customer_id"]: c for c in response.data} if response.data else {}
    except Exception as e:
        print(f"Error fetching customers lookup: {e}")
        return {}


def update_order_status_db(supabase, order_id, new_status):
    """Updates a cutting order status."""
    try:
        response = (
            supabase.table("cutting_orders")
            .update({"status": new_status})
            .eq("order_id", order_id)
            .execute()
        )
        return response.data is not None
    except Exception as e:
        print(f"Error updating order status: {e}")
        return False


def get_all_performance_logs(supabase):
    """Fetches recent butcher performance logs."""
    try:
        response = (
            supabase.table("butcher_performance_logs")
            .select("*")
            .order("work_date", desc=True)
            .limit(15)
            .execute()
        )
        return response.data if response.data else []
    except Exception as e:
        print(f"Error fetching performance logs: {e}")
        return []


def get_butchers_lookup(supabase):
    """Fetches a dictionary map of butchers for quick lookup."""
    try:
        response = (
            supabase.table("butchers").select("butcher_id, butcher_name").execute()
        )
        return (
            {b["butcher_id"]: b["butcher_name"] for b in response.data}
            if response.data
            else {}
        )
    except Exception as e:
        print(f"Error fetching butchers lookup: {e}")
        return {}


# ===============================================
# VALUATION & AUDIT VIEWS
# ===============================================


def _get_pg_connection():
    """Helper to open a direct PostgreSQL connection using the working connection string."""
    conn_str = st.secrets.get("CONNECTION_STRING") or os.environ.get(
        "CONNECTION_STRING"
    )
    return psycopg2.connect(conn_str)


def get_biological_asset_valuation():
    """Fetches biological asset valuation view directly via Postgres."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM view_biological_asset_valuation;")
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                if not columns:
                    return []
            return [dict(zip(columns, row)) for row in rows]
    except Exception as e:
        print(f"Error in get_biological_asset_valuation: {e}")
        return []


def get_tag_unit_economics():
    """Fetches tag-level unit economics view directly via Postgres."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM view_tag_unit_economics;")
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                if not columns:
                    return []
            return pd.DataFrame(rows, columns=columns).to_dict(orient="records")
    except Exception as e:
        print(f"Error in get_tag_unit_economics: {e}")
        return []


def get_feed_inventory_audit():
    """Fetches feed inventory audit view directly via Postgres."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("SELECT * FROM view_feed_inventory_audit;")
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                if not columns:
                    return []
            return pd.DataFrame(rows, columns=columns).to_dict(orient="records")
    except Exception as e:
        print(f"Error in get_feed_inventory_audit: {e}")
        return []


# ==========================================
# MONTHLY RATION PLANS & WEIGHT LOG HELPERS
# ==========================================


def _coerce_date(val):
    """Converts date, datetime, ISO string, or None into a datetime.date object."""
    if val is None or val == "":
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    try:
        return pd.to_datetime(val).date()
    except Exception:
        return None


def get_weight_tier(weight_kg: float) -> str:
    """Classifies live weight into Fattening weight brackets."""
    w = float(weight_kg or 0.0)
    if w < 30.0:
        return "< 30 kg"
    elif w <= 45.0:
        return "30-45 kg"
    return "> 45 kg"


def fetch_feed_ingredients() -> pd.DataFrame:
    """Fetches master feed ingredients from public.feed_ingredients."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute("""
                    SELECT ingredient_id, ingredient_name, feeding_group, unit_cost_egp
                    FROM public.feed_ingredients
                    ORDER BY feeding_group, ingredient_name;
                """)
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                return pd.DataFrame(rows, columns=columns)
    except Exception as e:
        print(f"Error in fetch_feed_ingredients: {e}")
        return pd.DataFrame()


def fetch_daily_ration_summary(schedule_month: str | None = None) -> pd.DataFrame:
    """Fetches combined daily ration summary rows from public.view_daily_ration_summary."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                if schedule_month:
                    cur.execute(
                        """
                        SELECT *
                        FROM public.view_daily_ration_summary
                        WHERE schedule_month = %s
                        ORDER BY recipe_type, category, weight_tier;
                        """,
                        (schedule_month,),
                    )
                else:
                    cur.execute("""
                        SELECT *
                        FROM public.view_daily_ration_summary
                        ORDER BY schedule_month DESC, recipe_type, category, weight_tier;
                    """)
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                return pd.DataFrame(rows, columns=columns)
    except Exception as e:
        print(f"Error in fetch_daily_ration_summary: {e}")
        return pd.DataFrame()


def fetch_ration_plan_items(plan_id: int) -> pd.DataFrame:
    """Fetches ration items joined with feed_ingredients for a given plan_id."""
    try:
        with _get_pg_connection() as conn:
            with conn.cursor() as cur:
                cur.execute(
                    """
                    SELECT
                        m.item_id,
                        m.plan_id,
                        m.ingredient_id,
                        i.ingredient_name,
                        i.feeding_group,
                        i.unit_cost_egp,
                        m.allocation_mode,
                        m.allocation_val
                    FROM public.monthly_ration_items m
                    JOIN public.feed_ingredients i
                        ON i.ingredient_id = m.ingredient_id
                    WHERE m.plan_id = %s
                    ORDER BY i.feeding_group, i.ingredient_name;
                    """,
                    (int(plan_id),),
                )
                rows = cur.fetchall()
                columns = [desc[0] for desc in (cur.description or [])]
                return pd.DataFrame(rows, columns=columns)
    except Exception as e:
        print(f"Error in fetch_ration_plan_items: {e}")
        return pd.DataFrame()


def calculate_weight_log_feed(
    ration_df: pd.DataFrame,
    weigh_date,
    prev_weigh_date,
    category: str,
    ref_weight_kg: float,
) -> tuple[float, int]:
    """
    Returns (feed_consumed_since_last_kg, feed_cost_egp) for a weighing interval
    using public.view_daily_ration_summary.
    """
    curr_dt = _coerce_date(weigh_date)
    prev_dt = _coerce_date(prev_weigh_date)
    if curr_dt is None or prev_dt is None or curr_dt <= prev_dt:
        return 0.0, 0
    if ration_df is None or ration_df.empty:
        return 0.0, 0

    elapsed_days = (curr_dt - prev_dt).days
    target_month = curr_dt.strftime("%Y-%m")
    month_df = ration_df[ration_df["schedule_month"] == target_month]
    if month_df.empty:
        return 0.0, 0

    tier = get_weight_tier(float(ref_weight_kg or 0.0))

    # 1. Fattening match by weight_tier
    match = month_df[
        (month_df["recipe_type"] == "Fattening") & (month_df["weight_tier"] == tier)
    ]
    # 2. General Herd match by exact category
    if match.empty and category:
        match = month_df[
            (month_df["recipe_type"] == "General Herd")
            & (month_df["category"] == category)
        ]
    # 3. Fallback to General Herd 'ALL'
    if match.empty:
        match = month_df[
            (month_df["recipe_type"] == "General Herd")
            & (month_df["weight_tier"] == "ALL")
        ]

    if match.empty:
        return 0.0, 0

    row = match.iloc[0]
    daily_kg = float(row.get("total_daily_kg_head") or 0.0)
    blended_cost = float(row.get("blended_cost_per_kg_egp") or 0.0)

    feed_consumed_kg = round(elapsed_days * daily_kg, 2)
    feed_cost_egp = int(round(elapsed_days * daily_kg * blended_cost))
    return feed_consumed_kg, feed_cost_egp


def expand_plan_withdrawal_kg(
    plan_row: dict,
    items_df: pd.DataFrame,
    head_count: int,
    days_covered: int,
) -> pd.DataFrame:
    """
    Expands a monthly_ration_plans header row and its monthly_ration_items rows
    into actual ingredient kilograms to withdraw for head_count * days_covered.
    """
    rough_kg_head = float((plan_row or {}).get("rough_food_kg_head") or 0.0)
    heads = int(head_count or 0)
    days = int(days_covered or 0)
    if items_df is None or items_df.empty or heads <= 0 or days <= 0:
        return pd.DataFrame(
            columns=[
                "ingredient_id",
                "ingredient_name",
                "feeding_group",
                "allocation_mode",
                "allocation_val",
                "kg_per_head_day",
                "total_withdrawal_kg",
            ]
        )

    rows = []
    for _, item in items_df.iterrows():
        mode = item.get("allocation_mode")
        val = float(item.get("allocation_val") or 0.0)
        if mode == "PCT_OF_ROUGH":
            kg_per_head_day = rough_kg_head * (val / 100.0)
        elif mode == "KG_PER_HEAD":
            kg_per_head_day = val
        else:
            kg_per_head_day = 0.0

        total_kg = round(heads * days * kg_per_head_day, 3)
        rows.append(
            {
                "ingredient_id": int(item["ingredient_id"]),
                "ingredient_name": item["ingredient_name"],
                "feeding_group": item["feeding_group"],
                "allocation_mode": mode,
                "allocation_val": val,
                "kg_per_head_day": round(kg_per_head_day, 4),
                "total_withdrawal_kg": total_kg,
            }
        )
    return pd.DataFrame(rows)

    # ===========================================
    # Page 5 Functions
    # ============================================


# from typing import Dict, Iterable, Tuple
# import pandas as pd


def save_monthly_ration_plan(
    schedule_month: str,
    recipe_type: str,
    category: str,
    weight_tier: str,
    rough_food_kg_head: float,
    dry_food_kg_head: float,
    notes: str,
    items_to_save: Iterable[Tuple[int, str, float]],
) -> int:
    """
    Upserts a monthly ration plan header and replaces its ingredient rows in
    public.monthly_ration_items. Returns the persisted plan_id.
    items_to_save yields (ingredient_id, allocation_mode, allocation_val).
    """
    execute_custom_query(
        """
        INSERT INTO public.monthly_ration_plans (
            schedule_month, recipe_type, category, weight_tier,
            rough_food_kg_head, dry_food_kg_head, notes
        )
        VALUES (%s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (schedule_month, category, weight_tier)
        DO UPDATE SET
            recipe_type = EXCLUDED.recipe_type,
            rough_food_kg_head = EXCLUDED.rough_food_kg_head,
            dry_food_kg_head = EXCLUDED.dry_food_kg_head,
            notes = EXCLUDED.notes;
        """,
        (
            str(schedule_month),
            str(recipe_type),
            str(category),
            str(weight_tier),
            float(rough_food_kg_head),
            float(dry_food_kg_head),
            str(notes or "").strip(),
        ),
        is_select=False,
    )

    plan_df = execute_custom_query(
        """
        SELECT plan_id FROM public.monthly_ration_plans
        WHERE schedule_month = %s AND category = %s AND weight_tier = %s;
        """,
        (str(schedule_month), str(category), str(weight_tier)),
        is_select=True,
    )
    if not isinstance(plan_df, pd.DataFrame) or plan_df.empty:
        raise RuntimeError("Failed to retrieve saved monthly_ration_plans.plan_id.")

    plan_id = int(plan_df.iloc[0]["plan_id"])
    execute_custom_query(
        "DELETE FROM public.monthly_ration_items WHERE plan_id = %s;",
        (plan_id,),
        is_select=False,
    )

    for ing_id, alloc_mode, alloc_val in items_to_save:
        if alloc_mode != "NONE" and float(alloc_val) > 0:
            execute_custom_query(
                """
                INSERT INTO public.monthly_ration_items (
                    plan_id, ingredient_id, allocation_mode, allocation_val
                )
                VALUES (%s, %s, %s, %s);
                """,
                (plan_id, int(ing_id), str(alloc_mode), round(float(alloc_val), 4)),
                is_select=False,
            )

    return plan_id


def clean_item_name(val: str) -> str:
    return re.sub(r"\s+", " ", str(val or "")).strip()


def normalize_ingredient_key(val: str) -> str:
    """Maps variant ingredient names from inventory_logs/GL 5010 to canonical keys."""
    s = clean_item_name(val).lower()
    if not s:
        return ""
    if "barseem" in s or "برسيم" in s:
        return "Barseem Hegazy"
    if "hay" in s or "bean" in s or "تبن" in s:
        return "Hay Bean"
    if "corn" in s or "ذرة" in s:
        return "Corn"
    if "wheat" in s or "غلة" in s or "قمح" in s:
        return "Wheat"
    if "radda" in s or "bran" in s or "ردة" in s:
        return "Radda"
    if "soy" in s or "صويا" in s:
        return "Soybeans"
    if "barley" in s or "شعير" in s:
        return "Barley"
    return clean_item_name(val)


def match_master_ingredient_name(
    canonical_key: str, master_names: List[str]
) -> Optional[str]:
    """Finds the exact ingredient_name in feed_ingredients matching a canonical key."""
    if not canonical_key or not master_names:
        return None
    for m in master_names:
        if normalize_ingredient_key(m) == canonical_key:
            return m
    return None


def normalize_category(val) -> str:
    text = str(val).strip() if pd.notna(val) else ""
    if text == "Ewe":
        return "Ewes"
    if text in (
        "(Small) - (Female))",
        "(Small) - (Female)",
        "Small - Female",
        "Small-Female",
    ):
        return "(Small) (Female)"
    if text in ("(Small) - (Male)", "Small - Male", "Small-Male"):
        return "(Small) (Male)"
    return text


def _extract_logged_total(comment_val) -> Optional[float]:
    if comment_val is None or (isinstance(comment_val, float) and pd.isna(comment_val)):
        return None
    m = re.search(r"Total:\s*\$?([\d,]+(?:\.\d+)?)", str(comment_val))
    if m:
        try:
            return float(m.group(1).replace(",", ""))
        except ValueError:
            return None
    return None


def build_actual_purchase_intelligence(
    df_inv_logs: pd.DataFrame,
    df_tx: pd.DataFrame,
    master_names: List[str],
    ing_cost_lookup: Dict[str, float],
    stock_lookup: Dict[str, float],
    lookback_days: Optional[int] = None,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Reconciles actual feed purchases from inventory_logs (excluding STOCKTAKE_ADJ)
    and approved GL 5010 DEBIT rows in financial_transactions.
    """
    cutoff_dt: Optional[date] = None
    if lookback_days is not None and lookback_days > 0:
        cutoff_dt = date.today() - timedelta(days=lookback_days)

    inv_rows = pd.DataFrame()
    if df_inv_logs is not None and not df_inv_logs.empty:
        il = df_inv_logs.copy()
        if "comments" in il.columns:
            il = il[
                ~il["comments"]
                .astype(str)
                .str.contains("STOCKTAKE_ADJ", case=False, na=False)
            ].copy()
        qty_values = (
            il["quantity_change"]
            if "quantity_change" in il.columns
            else pd.Series(0.0, index=il.index)
        )
        il["_qty"] = pd.to_numeric(qty_values, errors="coerce").fillna(0.0)
        il = il[il["_qty"] > 0].copy()
        received_dates = (
            il["received_date"]
            if "received_date" in il.columns
            else pd.Series(pd.NaT, index=il.index)
        )
        il["_dt"] = pd.to_datetime(received_dates, errors="coerce").dt.date
        if cutoff_dt is not None:
            il = il[il["_dt"].notna() & (il["_dt"] >= cutoff_dt)].copy()
        item_names = (
            il["item_name"]
            if "item_name" in il.columns
            else pd.Series("", index=il.index)
        )
        il["_canon"] = item_names.apply(normalize_ingredient_key)
        il["_logged_total"] = (
            il["comments"].apply(_extract_logged_total)
            if "comments" in il.columns
            else None
        )
        il = il[il["_canon"] != ""].copy()

        if not il.empty:
            inv_rows = il.groupby(["_dt", "_canon"], as_index=False).agg(
                purchased_kg=("_qty", "sum"),
                inv_logged_total=(
                    "_logged_total",
                    lambda s: s.dropna().sum() if s.notna().any() else None,
                ),
            )

    tx_rows = pd.DataFrame()
    if df_tx is not None and not df_tx.empty and "account_code" in df_tx.columns:
        gl = df_tx[df_tx["account_code"].astype(str).str.strip() == "5010"].copy()
        if "approved" in gl.columns:
            gl = gl[pd.to_numeric(gl["approved"], errors="coerce") == 1].copy()
        if "tx_flow" in gl.columns:
            gl = gl[gl["tx_flow"].astype(str).str.upper().str.strip() == "DEBIT"].copy()

        desc_s = (
            gl["description"].astype(str)
            if "description" in gl.columns
            else pd.Series("", index=gl.index)
        )
        exclude_mask = (
            desc_s.str.startswith("Audited Feed Sync", na=False)
            | desc_s.str.contains("Manual feed cost allocation", case=False, na=False)
            | desc_s.str.contains(
                "Payment for feed consumed by Tag", case=False, na=False
            )
            | desc_s.str.contains("تقاوي", na=False)
            | desc_s.str.contains("ايجار", na=False)
        )
        gl = gl[~exclude_mask].copy()
        gl["_dt"] = (
            pd.to_datetime(gl["date"], errors="coerce").dt.date
            if "date" in gl.columns
            else pd.NaT
        )
        if cutoff_dt is not None:
            gl = gl[gl["_dt"].notna() & (gl["_dt"] >= cutoff_dt)].copy()
        desc_s = (
            gl["description"]
            if "description" in gl.columns
            else pd.Series("", index=gl.index)
        )
        gl["_canon"] = desc_s.apply(normalize_ingredient_key)
        amount_s = (
            gl["amount"] if "amount" in gl.columns else pd.Series(0.0, index=gl.index)
        )
        gl["_amt"] = pd.to_numeric(amount_s, errors="coerce").fillna(0.0)
        gl = gl[(gl["_canon"] != "") & (gl["_amt"] > 0)].copy()

        if not gl.empty:
            tx_rows = gl.groupby(["_dt", "_canon"], as_index=False).agg(
                gl_amount=("_amt", "sum"),
            )

    if inv_rows.empty and tx_rows.empty:
        return pd.DataFrame(), pd.DataFrame()

    if inv_rows.empty:
        paired = tx_rows.copy()
        paired["purchased_kg"] = 0.0
        paired["inv_logged_total"] = None
    elif tx_rows.empty:
        paired = inv_rows.copy()
        paired["gl_amount"] = None
    else:
        paired = pd.merge(inv_rows, tx_rows, on=["_dt", "_canon"], how="outer")

    paired["purchased_kg"] = pd.to_numeric(
        paired["purchased_kg"], errors="coerce"
    ).fillna(0.0)
    paired["resolved_cost"] = paired["inv_logged_total"].fillna(paired["gl_amount"])
    paired["unit_price_egp"] = paired.apply(
        lambda r: (
            round(float(r["resolved_cost"]) / float(r["purchased_kg"]), 3)
            if pd.notna(r["resolved_cost"]) and float(r["purchased_kg"]) > 0
            else None
        ),
        axis=1,
    )
    paired = paired.sort_values(["_dt", "_canon"]).reset_index(drop=True)

    valid_kg = paired[paired["purchased_kg"] > 0].copy()
    if valid_kg.empty:
        return pd.DataFrame(), paired

    summary_rows = []
    total_all_purchased_kg = float(valid_kg["purchased_kg"].sum())

    for canon_key, grp in valid_kg.groupby("_canon"):
        master_nm = match_master_ingredient_name(str(canon_key), master_names) or str(
            canon_key
        )
        tot_kg = float(grp["purchased_kg"].sum())
        priced_sub = grp[grp["resolved_cost"].notna() & (grp["purchased_kg"] > 0)]
        priced_kg = (
            float(priced_sub["purchased_kg"].sum()) if not priced_sub.empty else 0.0
        )
        tot_cost = (
            float(priced_sub["resolved_cost"].sum()) if not priced_sub.empty else 0.0
        )
        w_avg = round(tot_cost / priced_kg, 3) if priced_kg > 0 else None
        prices_series = grp["unit_price_egp"].dropna()
        min_p = (
            round(float(prices_series.min()), 3) if not prices_series.empty else None
        )
        max_p = (
            round(float(prices_series.max()), 3) if not prices_series.empty else None
        )
        latest_p = (
            round(float(prices_series.iloc[-1]), 3) if not prices_series.empty else None
        )

        summary_rows.append(
            {
                "canonical_key": canon_key,
                "master_name": master_nm,
                "deliveries": int(len(grp)),
                "total_purchased_kg": round(tot_kg, 2),
                "priced_kg": round(priced_kg, 2),
                "total_cost_egp": round(tot_cost, 2),
                "weighted_avg_price": w_avg,
                "latest_price": latest_p,
                "min_price": min_p,
                "max_price": max_p,
                "current_master_cost": round(
                    float(ing_cost_lookup.get(master_nm, 0.0)), 3
                ),
                "current_stock_kg": round(float(stock_lookup.get(master_nm, 0.0)), 2),
                "purchase_mix_pct": (
                    round((tot_kg / total_all_purchased_kg) * 100.0, 2)
                    if total_all_purchased_kg > 0
                    else 0.0
                ),
            }
        )

    df_summary = (
        pd.DataFrame(summary_rows)
        .sort_values("total_purchased_kg", ascending=False)
        .reset_index(drop=True)
    )
    return df_summary, paired


RATION_ELIGIBLE_CATEGORIES = [
    "Fattening",
    "Ewes",
    "Pregnant",
    "Permanent Sire",
    "(Small) (Female)",
    "(Small) (Male)",
]


def compute_live_ration_eligible_counts(df_herd: pd.DataFrame) -> dict:
    """
    Returns live ration-eligible headcounts per category from public.herd:
      - Keeps only status == 'Active/Healthy' (case-insensitive)
      - Excludes unweaned (Small) lambs where age_days <= 61
      - Normalizes category names with normalize_category()
      - Counts 1 row = 1 animal (head)
    """
    counts = {cat: 0 for cat in RATION_ELIGIBLE_CATEGORIES}
    if df_herd is None or df_herd.empty or "category" not in df_herd.columns:
        return counts

    work = df_herd.copy()

    # 1. Keep only Active/Healthy animals
    if "status" in work.columns:
        work = work[
            work["status"].fillna("").astype(str).str.strip().str.lower()
            == "active/healthy"
        ].copy()

    if work.empty:
        return counts

    # 2. Exclude unweaned 0-2 month small lambs (age_days <= 61)
    if "birth_date" in work.columns:
        bdt = pd.to_datetime(work["birth_date"], errors="coerce")
        age_days = (pd.Timestamp.today().normalize() - bdt).dt.days
        is_small = (
            work["category"]
            .fillna("")
            .astype(str)
            .str.contains("small", case=False, na=False)
        )
        work = work[~(is_small & (age_days <= 61))].copy()

    if work.empty:
        return counts

    # 3. Normalize category and count rows
    work["_cat_norm"] = work["category"].apply(normalize_category)
    vc = work["_cat_norm"].value_counts()
    for cat in RATION_ELIGIBLE_CATEGORIES:
        counts[cat] = int(vc.get(cat, 0))

    return counts
