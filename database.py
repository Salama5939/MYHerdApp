import streamlit as st
import psycopg2
from psycopg2.extras import RealDictCursor
import pandas as pd  # type: ignore[reportMissingModuleSource]
import os
from datetime import datetime
import importlib
from supabase import Client, create_client  # type: ignore[reportMissingImports]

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
    # Now this works because 'st' is defined above
    conn_str = st.secrets["CONNECTION_STRING"]
    conn = psycopg2.connect(conn_str)
    with conn.cursor() as cursor:
        cursor.execute("SET search_path TO public;")
    return conn


def init_db():
    """Initializes database tables in the public schema."""
    conn = (
        create_connection()
    )  # Establishes a connection to the PostgreSQL database using the connection string from Streamlit secrets.

    cursor = conn.cursor()  # Using 'public.' prefix to guarantee visibility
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
            weigh_date DATE NOT NULL, # Modified to DATE type for consistency
            comments TEXT,
            entry_date DATE NOT NULL, # Added entry_date to track when the log was entered
            feed_cost REAL DEFAULT 0.0, # Added feed_cost to track the cost of feed consumed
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


import streamlit as st


@st.cache_data(ttl=60)  # This stores the data in memory for 60 seconds
def get_table_data(table_name):
    """Retrieves records using public schema."""
    conn = (
        create_connection()
    )  # Establishes a connection to the PostgreSQL database using the connection string from Streamlit secrets.

    query = f"SELECT * FROM public.{table_name}"  # Using 'public.' prefix to guarantee visibility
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


# ... (Keep your existing helper functions like add_animal, etc., below here)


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
    # 🟢 Changed ? to %s for PostgreSQL
    query = "UPDATE herd SET category = %s WHERE tag_no = %s"
    execute_custom_query(query, (new_category, tag_no), is_select=False)


# Old function commented out for future reference; replaced by register_birth_and_update_herd in app.py
# def register_birth_event(
#    ewe_tag, birth_date, lambs_count, foster_ewe=None, comments=""
# ):
#    """Logs a successful lambing birth occurrence with optional foster/comment specs."""
#    query = """
#        INSERT INTO birth_records (ewe_tag_no, birth_date, lambs_count, foster_ewe_tag, comments)
#        VALUES (%s, %s, %s, %s, %s)
#    """
#    execute_custom_query(
#        query, (ewe_tag, birth_date, lambs_count, foster_ewe, comments), is_select=False
#    )

# New function to handle both birth registration and herd update in a single transaction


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
    # 1. Define the SQL INSERT statement
    # We now include feed_cost in both the column list and the values list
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

    # 2. Set the entry date to the current date
    entry_date = datetime.now().date()

    # 3. Define the data tuple
    # The order MUST match the columns listed in the query above
    params = (tag_no, weight, feed_kg, feed_cost, weigh_date, comments, entry_date)

    # 4. Execute the command
    execute_custom_query(query, params, is_select=False)


def insert_weight_log(
    tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date
):
    # 7 arguments
    query = """
        INSERT INTO weight_logs (tag_no, weight_kg, feed_consumed_since_last_kg, feed_cost, weigh_date, comments, entry_date)
        VALUES (%s, %s, %s, %s, %s, %s, %s);
    """
    params = (tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date)
    execute_custom_query(query, params, is_select=False)


def update_weight_log(
    log_id, tag_no, weight_kg, feed_kg, feed_cost, weigh_date, comments, entry_date
):
    # 8 arguments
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

    # 1. Logic check: If a valid sale price (> 0) is provided, update financial columns
    if sale_price is not None and float(sale_price) > 0:
        # Update status AND financial data
        query = """
            UPDATE herd 
            SET status = %s, sale_price = %s, sale_date = %s 
            WHERE tag_no = %s
        """
        execute_custom_query(
            query, (structural_status, sale_price, date_str, tag_no), is_select=False
        )
    else:
        # No price provided (e.g., Status changed to "Died" or "Donate"),
        # so just update the status without touching financial columns.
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


# import psycopg2
# import streamlit as st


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
        return user  # Returns (username, role) if found, or None if incorrect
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
    # We dynamically insert the table and column names, but safely parameterize the values
    query = f"UPDATE {table_name} SET {target_column} = %s WHERE {pk_column} = %s"
    execute_custom_query(query, (new_value, pk_value), is_select=False)


def draw_home_button():
    """Renders a consistent 'Return to Dashboard' button."""
    # We use st.container to ensure it stays neatly at the top
    if st.button("⬅️ Return to Control Room"):
        st.switch_page("Dashboard.py")


def update_table_record(table_name, key_column, record_id, column_name, new_value):
    """Updates a record using a dynamic key column."""
    conn = get_supabase_connection()
    cur = conn.cursor()
    # Dynamic column names: We use the key_column provided by the UI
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
    # Ensure get_supabase_connection() is available in this file
    with get_supabase_connection() as conn:
        with conn.cursor() as cur:
            try:
                # 1. Log the transaction (The History)
                sql_log = """
                    INSERT INTO inventory_logs (item_name, quantity_change, received_date, comments)
                    VALUES (%s, %s, %s, %s);
                """
                cur.execute(
                    sql_log, (item_name, quantity_shift, received_date, comments)
                )

                # 2. Update the current balance (The Inventory Table)
                sql_update = """
                    UPDATE inventory 
                    SET quantity_kg = quantity_kg + %s,
                        cost_per_kg = %s
                    WHERE item_name = %s;
                """
                cur.execute(sql_update, (quantity_shift, unit_cost, item_name))

                # Commit both actions together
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
            st.switch_page("Dashboard.py")  # Ensure this matches your home file name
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
        # Check if customer exists
        response = (
            supabase.table("customers")
            .select("customer_id")
            .eq("mobile_number", mobile)
            .execute()
        )
        if response.data and len(response.data) > 0:
            return response.data[0]["customer_id"]

        # If not, insert new customer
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
            **parts_dict,  # Unpacks the 12 part checkboxes (e.g., part_head=True/False, etc.)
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
            "task_role": task_role,  # 'Slaughtering' or 'Cutting'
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
# This is a new added section to fetch the active herd biological asset valuation view from Supabase.
# ===============================================
# These functions are designed to be called from the Streamlit pages, such as 14_Executive_Reports.py, to retrieve and display the valuation data.
# Only the get_biological_asset_valuation function is used in the report page, but the others are provided for future expansion if needed.
# Overall, these functions encapsulate the database access logic and provide a clean interface for the Streamlit app to retrieve the necessary data without exposing raw SQL queries in the page code.
# ================================================
import psycopg2
import os
import streamlit as st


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
