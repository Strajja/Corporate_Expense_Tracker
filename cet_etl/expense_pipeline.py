import json
import os
from datetime import datetime
import pandas as pd
from sqlalchemy import create_engine, text
from sqlalchemy.exc import OperationalError


def get_database_engine():
    """
    Connects to the primary PostgreSQL database on port 5433.
    Falls back to a local SQLite database with the identical schema if PostgreSQL is offline.
    """
    pg_uri = os.getenv("CET_DB_URI", "postgresql+psycopg2://postgres:postgres@localhost:5433/cet_db")
    pg_engine = create_engine(pg_uri)
    try:
        with pg_engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("[INFO] Connected to PostgreSQL database (cet_db).")
        return pg_engine, "postgresql"
    except OperationalError:
        print("[WARN] PostgreSQL on port 5433 is offline. Using local SQLite fallback (cet_local_demo.db).")
        sqlite_engine = create_engine("sqlite:///cet_local_demo.db")
        initialize_fallback_schema(sqlite_engine)
        return sqlite_engine, "sqlite"


def initialize_fallback_schema(engine) -> None:
    """
    Creates users and expenses tables in SQLite matching the production PostgreSQL schema
    and seeds baseline employee records if empty.
    """
    with engine.begin() as conn:
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY,
                first_name TEXT NOT NULL,
                last_name TEXT NOT NULL,
                username TEXT NOT NULL UNIQUE,
                email_address TEXT NOT NULL,
                role TEXT NOT NULL
            )
        """))
        conn.execute(text("""
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                description TEXT NOT NULL,
                category TEXT NOT NULL,
                amount REAL NOT NULL,
                date TEXT NOT NULL,
                status TEXT NOT NULL,
                comment TEXT,
                employee_id INTEGER NOT NULL,
                FOREIGN KEY (employee_id) REFERENCES users(id)
            )
        """))

        user_count = conn.execute(text("SELECT COUNT(*) FROM users")).scalar()
        if user_count == 0:
            conn.execute(text("""
                INSERT INTO users (id, first_name, last_name, username, email_address, role) VALUES
                (1, 'System', 'Admin', 'admin', 'admin@cet.com', 'ADMIN'),
                (2, 'Nikola', 'Djordjevic', 'nikola.djordjevic', 'nikola.djordjevic@cet.com', 'EMPLOYEE'),
                (3, 'Jovana', 'Markovic', 'jovana.markovic', 'jovana.markovic@cet.com', 'EMPLOYEE'),
                (4, 'David', 'Wilson', 'david.wilson', 'david.wilson@cet.com', 'EMPLOYEE'),
                (5, 'Sarah', 'Johnson', 'sarah.johnson', 'sarah.johnson@cet.com', 'EMPLOYEE')
            """))


def load_codebook(filepath: str = "codebooks.json") -> dict:
    """
    Loads standardization rules and anomaly thresholds from an external JSON configuration.
    """
    with open(filepath, "r", encoding="utf-8") as f:
        return json.load(f)


def generate_mock_source_files() -> None:
    """
    Generates a messy raw Excel submission file and an external accounting source CSV
    to demonstrate ETL cleaning, anomaly detection, and source-data reconciliation.
    """
    raw_submissions = [
        {"external_ref": "TX-1001", "employee_id": 2, "description": "Client Dinner Belgrade", "category": "reprezentacija", "amount": 6500.00, "date": "2026-12-01", "status": "APPROVED"},
        {"external_ref": "TX-1002", "employee_id": 2, "description": "Airport Taxi Transfer", "category": "Transport", "amount": 2800.00, "date": "2026-12-02", "status": "APPROVED"},
        {"external_ref": "TX-1003", "employee_id": 3, "description": "Cloud Architecture Course", "category": "kurs", "amount": 18500.00, "date": "2026-12-03", "status": "APPROVED"},
        {"external_ref": "TX-1004", "employee_id": 3, "description": "  Ergonomic Monitor 27in ", "category": "oprema", "amount": 34000.00, "date": "2026-12-04", "status": "PENDING"},
        {"external_ref": "TX-1005", "employee_id": 4, "description": "Client Lunch Meeting", "category": "client lunch", "amount": 5200.00, "date": "2026-12-05", "status": "APPROVED"},
        {"external_ref": "TX-1006", "employee_id": 4, "description": "Client Lunch Meeting", "category": "client lunch", "amount": 5200.00, "date": "2026-12-05", "status": "PENDING"},
        {"external_ref": "TX-1007", "employee_id": 5, "description": "VIP Executive Dinner Outlier", "category": "vecera", "amount": 92000.00, "date": "2026-12-06", "status": "APPROVED"},
        {"external_ref": "TX-1008", "employee_id": 2, "description": "Fuel Receipt", "category": "gorivo", "amount": 4900.00, "date": "2026-12-07", "status": "REJECTED"},
        # Dirty records that must be caught and exported to rejected_expenses.xlsx
        {"external_ref": "TX-1009", "employee_id": 3, "description": "Negative Refund Error", "category": "oprema", "amount": -1500.00, "date": "2026-12-08", "status": "PENDING"},
        {"external_ref": "TX-1010", "employee_id": 4, "description": "Unmapped Miscellaneous Item", "category": "ostalo_nepoznato", "amount": 3100.00, "date": "2026-12-08", "status": "PENDING"},
        {"external_ref": "TX-1011", "employee_id": 5, "description": "Corrupted Date Entry", "category": "education", "amount": 11000.00, "date": "2026-99-99", "status": "PENDING"},
    ]
    pd.DataFrame(raw_submissions).to_excel("raw_expenses_input.xlsx", index=False)

    # External accounting source ledger used for source-data verification (contains intentional discrepancies)
    accounting_source = [
        {"external_ref": "TX-1001", "settled_amount": 6500.00, "accounting_date": "2026-12-01"},
        {"external_ref": "TX-1002", "settled_amount": 2800.00, "accounting_date": "2026-12-02"},
        {"external_ref": "TX-1003", "settled_amount": 18000.00, "accounting_date": "2026-12-03"},  # 500 RSD discrepancy
        {"external_ref": "TX-1005", "settled_amount": 5200.00, "accounting_date": "2026-12-05"},
        # TX-1007 (92,000 RSD) is missing from accounting ledger -> flagged during reconciliation
    ]
    pd.DataFrame(accounting_source).to_csv("source_accounting_ledger.csv", index=False)
    print("[INFO] Generated sample raw Excel (raw_expenses_input.xlsx) and accounting source CSV (source_accounting_ledger.csv).")


def extract_transform_load(engine, codebook: dict) -> pd.DataFrame:
    """
    Cleans raw Excel data, standardizes categories using JSON codebook, exports invalid records
    with failure reasons, and loads valid records into the SQL database.
    """
    df = pd.read_excel("raw_expenses_input.xlsx")
    df["rejection_reason"] = ""

    # Standardize text fields and map categories via JSON codebook
    df["description"] = df["description"].astype(str).str.strip()
    df["clean_cat_key"] = df["category"].astype(str).str.strip().str.lower()
    df["standardized_category"] = df["clean_cat_key"].map(codebook["categories"])

    df.loc[df["standardized_category"].isna(), "rejection_reason"] += "Unmapped category; "

    # Validate numeric amounts
    df["amount"] = pd.to_numeric(df["amount"], errors="coerce")
    df.loc[df["amount"].isna() | (df["amount"] <= 0), "rejection_reason"] += "Non-positive or invalid amount; "

    # Validate dates
    df["parsed_date"] = pd.to_datetime(df["date"], errors="coerce").dt.strftime("%Y-%m-%d")
    df.loc[df["parsed_date"].isna(), "rejection_reason"] += "Invalid date format; "

    # Split invalid and valid datasets
    rejected_df = df[df["rejection_reason"] != ""].copy()
    valid_df = df[df["rejection_reason"] == ""].copy()

    if not rejected_df.empty:
        export_cols = ["external_ref", "employee_id", "description", "category", "amount", "date", "rejection_reason"]
        rejected_df[export_cols].to_excel("rejected_expenses.xlsx", index=False)
        print(f"[AUDIT] Exported {len(rejected_df)} invalid rows to rejected_expenses.xlsx.")

    # Load valid records into database
    if not valid_df.empty:
        db_records = pd.DataFrame({
            "description": valid_df["description"],
            "category": valid_df["standardized_category"],
            "amount": valid_df["amount"],
            "date": valid_df["parsed_date"],
            "status": valid_df["status"],
            "comment": "ETL Ref: " + valid_df["external_ref"].astype(str),
            "employee_id": valid_df["employee_id"].astype(int),
        })
        db_records.to_sql("expenses", engine, if_exists="append", index=False)
        print(f"[LOAD] Inserted {len(db_records)} standardized expense records into database.")

    return valid_df


def detect_anomalies(df: pd.DataFrame, thresholds: dict) -> pd.DataFrame:
    """
    Identifies statistical outliers, high-value deviations, and potential duplicate submissions
    to support business process auditing.
    """
    anomalies = []

    # Calculate category-level mean and standard deviation
    stats = df.groupby("standardized_category")["amount"].agg(["mean", "std"]).reset_index()
    merged = df.merge(stats, on="standardized_category", how="left")

    # Flag potential duplicate submissions (same employee, amount, and date)
    merged["is_duplicate"] = merged.duplicated(subset=["employee_id", "amount", "parsed_date"], keep=False)

    for _, row in merged.iterrows():
        reasons = []
        z_score = 0.0
        if pd.notna(row["std"]) and row["std"] > 0:
            z_score = (row["amount"] - row["mean"]) / row["std"]

        if z_score > thresholds["z_score_limit"] or row["amount"] >= thresholds["high_value_rsd"]:
            reasons.append(f"High value deviation (Amount: {row['amount']:.2f}, Category Avg: {row['mean']:.2f})")

        if row["is_duplicate"]:
            reasons.append("Potential duplicate submission (identical employee, amount, and date)")

        if reasons:
            anomalies.append({
                "external_ref": row["external_ref"],
                "employee_id": row["employee_id"],
                "category": row["standardized_category"],
                "description": row["description"],
                "amount": row["amount"],
                "date": row["parsed_date"],
                "status": row["status"],
                "anomaly_flag": " | ".join(reasons)
            })

    return pd.DataFrame(anomalies)


def reconcile_with_source_data(valid_df: pd.DataFrame) -> pd.DataFrame:
    """
    Cross-checks approved application expenses against the external accounting CSV ledger
    to verify data integrity and catch unrecorded or mismatched transactions.
    """
    source_df = pd.read_csv("source_accounting_ledger.csv")
    approved_app = valid_df[valid_df["status"] == "APPROVED"][
        ["external_ref", "employee_id", "standardized_category", "amount", "parsed_date"]
    ].copy()

    reconciled = approved_app.merge(source_df, on="external_ref", how="outer")
    reconciled["amount"] = reconciled["amount"].fillna(0.0)
    reconciled["settled_amount"] = reconciled["settled_amount"].fillna(0.0)
    reconciled["variance"] = reconciled["amount"] - reconciled["settled_amount"]

    def classify_audit_status(row):
        if row["settled_amount"] == 0.0:
            return "MISSING_IN_ACCOUNTING_SOURCE"
        if row["amount"] == 0.0:
            return "MISSING_IN_APP_DATABASE"
        if abs(row["variance"]) > 0.01:
            return "AMOUNT_MISMATCH"
        return "VERIFIED_MATCH"

    reconciled["audit_status"] = reconciled.apply(classify_audit_status, axis=1)
    return reconciled


def generate_executive_report(engine, valid_df: pd.DataFrame, codebook: dict) -> None:
    """
    Executes SQL analytical queries and exports a multi-sheet executive Excel report
    covering KPIs, category breakdowns, anomaly detection, and source-data reconciliation.
    """
    sql_query = text("""
        SELECT 
            e.id AS expense_id,
            u.first_name || ' ' || u.last_name AS employee_name,
            u.username,
            e.category,
            e.description,
            e.amount,
            e.date,
            e.status,
            e.comment
        FROM expenses e
        JOIN users u ON e.employee_id = u.id
        ORDER BY e.date DESC, e.id DESC
    """)

    with engine.connect() as conn:
        db_df = pd.read_sql(sql_query, conn)

    # Sheet 1: Executive KPIs & Process Metrics
    total_records = len(db_df)
    approved_sum = db_df[db_df["status"] == "APPROVED"]["amount"].sum()
    pending_sum = db_df[db_df["status"] == "PENDING"]["amount"].sum()
    rejected_count = len(db_df[db_df["status"] == "REJECTED"])
    approval_rate = (len(db_df[db_df["status"] == "APPROVED"]) / total_records * 100) if total_records > 0 else 0

    kpi_df = pd.DataFrame([
        {"Metric": "Total Processed Expenses (DB)", "Value": total_records},
        {"Metric": "Total Approved Spend (RSD)", "Value": round(approved_sum, 2)},
        {"Metric": "Total Pending Spend (RSD)", "Value": round(pending_sum, 2)},
        {"Metric": "Rejected Submissions Count", "Value": rejected_count},
        {"Metric": "Process Approval Rate (%)", "Value": round(approval_rate, 2)},
        {"Metric": "Report Generated Timestamp", "Value": datetime.now().strftime("%Y-%m-%d %H:%M:%S")},
    ])

    # Sheet 2: Category & Status SQL-style Aggregation
    category_summary = (
        db_df.groupby(["category", "status"], as_index=False)
        .agg(
            transaction_count=("expense_id", "count"),
            total_amount_rsd=("amount", "sum"),
            average_amount_rsd=("amount", "mean")
        )
        .round(2)
    )

    # Sheet 3: Anomalies & Deviations
    anomalies_df = detect_anomalies(valid_df, codebook["anomaly_thresholds"])

    # Sheet 4: Source Data Reconciliation
    reconciliation_df = reconcile_with_source_data(valid_df)

    # Export all sheets with auto-adjusted column widths
    output_file = "executive_expense_report.xlsx"
    with pd.ExcelWriter(output_file, engine="openpyxl") as writer:
        kpi_df.to_excel(writer, sheet_name="Executive KPIs", index=False)
        category_summary.to_excel(writer, sheet_name="Category Breakdown", index=False)
        anomalies_df.to_excel(writer, sheet_name="Anomalies and Deviations", index=False)
        reconciliation_df.to_excel(writer, sheet_name="Source Reconciliation", index=False)
        db_df.to_excel(writer, sheet_name="Full Database Audit", index=False)

        for sheet_name in writer.sheets:
            worksheet = writer.sheets[sheet_name]
            for col in worksheet.columns:
                max_length = max(len(str(cell.value or "")) for cell in col)
                worksheet.column_dimensions[col[0].column_letter].width = min(max_length + 4, 45)

    print(f"[SUCCESS] Executive multi-sheet report generated: {output_file}")


if __name__ == "__main__":
    codebook_config = load_codebook("codebooks.json")
    generate_mock_source_files()
    db_engine, db_type = get_database_engine()
    cleaned_data = extract_transform_load(db_engine, codebook_config)
    generate_executive_report(db_engine, cleaned_data, codebook_config)